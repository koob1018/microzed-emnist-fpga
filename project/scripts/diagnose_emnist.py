"""Independent LiteRT check of the untouched course model and all input headers."""
from pathlib import Path
import hashlib,json,re
import numpy as np
from ai_edge_litert.interpreter import Interpreter, OpResolverType

root=Path(__file__).resolve().parents[1]
model_dir=root/'source/project_dnns_cpp_code/project_dnns_cpp_code/st_emnist_cnn'
out=root/'logs/emnist-diagnosis'
out.mkdir(parents=True,exist_ok=True)
model=(model_dir/'st_mnistv1_28_tfs_int8.tflite').read_bytes()
embedded=bytes(int(x,16) for x in re.findall(r'0x([0-9a-fA-F]{2})',(model_dir/'model_data.hh').read_text()))
assert model==embedded,'Embedded model differs from .tflite'
images=[];labels=[]
for i in range(1000):
    text=(model_dir/f'inputs/input_{i}.h').read_text()
    labels.append(int(re.search(r'label\s*=\s*(\d+)',text).group(1)))
    pixels=[int(x) for x in re.findall(r'\b\d+\b',text.split('= {',1)[1].split('};',1)[0])]
    assert len(pixels)==784,(i,len(pixels))
    assert all(0<=v<=255 for v in pixels)
    images.append(pixels)
images=np.array(images,dtype=np.uint8).reshape(-1,28,28,1)
labels=np.array(labels)
np.savez(out/'dataset.npz',images=images,labels=labels)
interpreter=Interpreter(model_content=model,num_threads=1,experimental_op_resolver_type=OpResolverType.BUILTIN_REF)
interpreter.allocate_tensors()
inp=interpreter.get_input_details()[0];output=interpreter.get_output_details()[0]
print('INPUT',inp,flush=True);print('OUTPUT',output,flush=True)
assert inp['dtype']==np.uint8 and list(inp['shape'])==[1,28,28,1]
def evaluate(data):
    values=[]
    for im in data:
        interpreter.set_tensor(inp['index'],im[None])
        interpreter.invoke()
        values.append(interpreter.get_tensor(output['index'])[0].copy())
    return np.array(values)
results=evaluate(images)
transposed=evaluate(images.transpose(0,2,1,3))
np.save(out/'litert_outputs.npy',results)
pred=results.argmax(1)
summary={'model_sha256':hashlib.sha256(model).hexdigest(),'embedded_model_identical':True,
 'runtime':'ai-edge-litert 2.3.0 BUILTIN_REF, single thread',
 'input':{'dtype':str(inp['dtype']),'shape':inp['shape'].tolist(),'quantization':inp['quantization']},
 'output':{'dtype':str(output['dtype']),'shape':output['shape'].tolist()},
 'samples':1000,'correct_original':int((pred==labels).sum()),
 'correct_transposed':int((transposed.argmax(1)==labels).sum()),
 'sample0':{'label':int(labels[0]),'prediction':int(pred[0]),'scores':results[0].tolist()},
 'mismatches':[{'sample':int(i),'label':int(labels[i]),'prediction':int(pred[i])} for i in np.flatnonzero(pred!=labels)]}
(out/'independent-results.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in summary.items() if k not in ('sample0','mismatches')},indent=2))
print('Sample 0:',summary['sample0'],flush=True)
# Export raw input stream for a separately compiled TFLM diagnostic executable.
(out/'inputs.bin').write_bytes(images.tobytes())
