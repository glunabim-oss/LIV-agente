"""Quitarle el fondo a un clip de LIV: de un video sobre gris liso a un WebM con transparencia.

    python taller/recorta_clip.py rvm_resnet50_fp32.onnx entrada.mp4 ui/clip-cuerpo-saluda.webm
    python taller/recorta_clip.py rvm_resnet50_fp32.onnx entrada.mp4 ui/clip-espera.webm --rostro

Solo hace falta al anadir o cambiar un clip; LIV no lo usa. Necesita ffmpeg, y numpy, opencv-python-headless y
onnxruntime. El modelo que separa a la persona es Robust Video Matting (se baja de las publicaciones de su
repositorio, PeterL1n/RobustVideoMatting; no viaja con LIV).

El modelo dice donde esta ella; lo demas es para que el borde quede limpio: el generador deja un filo claro
alrededor del pelo y del cuero, que sobre otro fondo se veria. El color del borde se toma de dentro, lo que tapa se
mide contra el fondo, y por dentro del contorno se le pone un filo de luz cian.
"""
import subprocess
import sys

import cv2
import numpy as np


def fondo(f, mascara):
    # el fondo es liso: un polinomio de grado 3 ajustado a lo que no es ella
    h,w=f.shape[:2]; s=8; g=cv2.resize(f,(w//s,h//s),interpolation=cv2.INTER_AREA).astype(np.float32); m=cv2.resize(mascara.astype(np.uint8),(w//s,h//s),interpolation=cv2.INTER_NEAREST)>0
    y,x=np.mgrid[0:h//s,0:w//s].astype(np.float32); x=x/(w//s)*2-1; y=y/(h//s)*2-1
    T=[x**i*y**j for i in range(4) for j in range(7) if i+j<=6]; A=np.stack(T,-1)
    v=~m; R=np.zeros_like(g)
    for c in range(3):
        k,*_=np.linalg.lstsq(A[v],g[...,c][v],rcond=None); R[...,c]=A@k
    return cv2.resize(R,(w,h),interpolation=cv2.INTER_CUBIC)


def tono(V):
    # luz, y cuanto tira a rojo o a azul: la piel es casi tan clara como el fondo, pero mas violeta
    return np.stack([V.mean(-1),2.2*(V[...,2]-V[...,1]),1.2*(V[...,0]-V[...,1])],-1)


def extiende(F,dentro):
    """El color de dentro, llevado hacia fuera: cada punto toma el del borde mas cercano."""
    _,l=cv2.distanceTransformWithLabels((~dentro).astype(np.uint8),cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
    ys,xs=np.nonzero(dentro); t=np.zeros((l.max()+1,2),np.int32); t[l[ys,xs]]=np.stack([ys,xs],1)
    E=F[t[l][...,0],t[l][...,1]]; S=cv2.GaussianBlur(E,(0,0),2.0)
    return np.where(dentro[...,None],F,S)


def viste(f,p,cara):
    h,w=p.shape; F=f.astype(np.float32); s=(p>.5).astype(np.uint8)
    B=fondo(f,cv2.dilate((p>.02).astype(np.uint8),np.ones((21,21)))>0); TB=tono(B)
    if cara:                                              # el hueco entre el mechon largo y el cuello es fondo
        D=np.sqrt(((tono(cv2.GaussianBlur(F,(0,0),1))-TB)**2).sum(-1)); y0,x0,x1=int(h*.76),int(w*.18),int(w*.36)
        q=np.ones((h,w),np.float32); q[y0:,x0:x1]=np.clip((D[y0:,x0:x1]-10)/14,0,1); p=p*q; s=(p>.5).astype(np.uint8)
    n,l,st,_=cv2.connectedComponentsWithStats(s,8); k=1+int(np.argmax(st[1:,4])); p=np.where(cv2.dilate((l==k).astype(np.uint8),np.ones((9,9)))>0,p,0); s=(l==k).astype(np.uint8)
    r=11 if cara else 7; dentro=cv2.erode(s,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(r,r)))>0
    E=extiende(F,dentro); d=tono(E)-TB; dd=(d*d).sum(-1)
    a=np.clip(((tono(F)-TB)*d).sum(-1)/np.maximum(dd,400),0,1); firme=np.clip((np.sqrt(dd)-60)/50,0,1)
    a=np.where(dentro,1,np.minimum(p,firme*np.clip(a*1.15-.05,0,1)+(1-firme))); a=np.clip((a-.06)/.9,0,1).astype(np.float32)
    filo=np.clip(1-cv2.GaussianBlur(a,(0,0),4.5 if cara else 2.8),0,1)*a*.55
    if cara: filo[int(h*.88):]*=.3
    C=E+filo[...,None]*(np.array([255,226,130],np.float32)-E)
    z=np.minimum(1,4*cv2.GaussianBlur((a>.01).astype(np.float32),(0,0),4))[...,None]; C=C*z+np.array([90,60,30],np.float32)*(1-z)
    return np.dstack([np.clip(C,0,255),a*255]).astype(np.uint8)


def main(modelo, entrada, salida, rostro):
    import onnxruntime
    red, video = onnxruntime.InferenceSession(modelo), cv2.VideoCapture(entrada)
    w, h = (720, 720) if rostro else (720, 1280)
    ffmpeg = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{w}x{h}", "-r", "24", "-i", "-",
         "-an", "-c:v", "libvpx-vp9", "-crf", "27", "-b:v", "0", "-g", "24", "-auto-alt-ref", "0", "-row-mt", "1",
         "-pix_fmt", "yuva420p", salida], stdin=subprocess.PIPE)
    memoria, primero = [np.zeros((1, 1, 1, 1), np.float32)] * 4, True
    while True:
        hay, f = video.read()
        if not hay:
            break
        f = cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA)
        x = (f[..., ::-1].astype(np.float32) / 255).transpose(2, 0, 1)[None]
        for _ in range(5 if primero else 1):              # la red recuerda: el primero, varias veces, para que arranque
            pide = dict(zip(("r1i", "r2i", "r3i", "r4i"), memoria), src=x, downsample_ratio=np.array([.6 if rostro else .4], np.float32))
            _, mascara, *memoria = red.run(None, pide)
        primero = False
        ffmpeg.stdin.write(viste(f, mascara[0, 0], rostro).tobytes())
    ffmpeg.stdin.close()
    return ffmpeg.wait()


if __name__ == "__main__":
    datos = [a for a in sys.argv[1:] if a != "--rostro"]
    if len(datos) != 3:
        sys.exit(__doc__)
    sys.exit(main(*datos, "--rostro" in sys.argv))
