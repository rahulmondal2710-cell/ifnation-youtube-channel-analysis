import sys
from PIL import Image
S='out/'
fs=[f'img/g{i}.png' for i in range(int(sys.argv[1]),int(sys.argv[2])+1)]
import os
fs=[f for f in fs if os.path.exists(f)]
sh=Image.new('RGB',(1800,506*((len(fs)+1)//2)))
for i,f in enumerate(fs):
    im=Image.open(f).convert('RGB'); print(f,im.size)
    sh.paste(im.resize((900,506)),((i%2)*900,(i//2)*506))
sh.save(S+sys.argv[3])
