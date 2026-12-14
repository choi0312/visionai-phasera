#define W 512
#define H 368
#define N (W*H)
typedef float f4 __attribute__((vector_size(16)));
static float input[N],parameters[100000];
static unsigned char mask[N];
static float a[N*8],b[N*4],c[N*2],z[N*24],y[N*16],x[N*16];
static float *cursor;
unsigned weights(){return (unsigned) parameters;}
unsigned feed(){return (unsigned) input;}
static void conv(float *src, float *dst, int width,int height,int ci,int co, int last){
  int radius=last?0:1;
  int n=co/4;
  f4 *filter=(f4*)cursor;
  f4 *bias=filter+(last?1:9)*ci*n;
  cursor=(float*)(bias+n);
  for(int h=0; h<height; h++)for(int w=0;w<width;w++){
    f4 acc[8];
    for(int j=0;j<n;j++)acc[j]=bias[j];
    for(int dy=-radius;dy<=radius;dy++){
      int yy=h+dy;
      if(yy<0||yy>=height)continue;
      for(int dx=-radius;dx<=radius;dx++){
        int xx=w+dx;
        if(xx<0||xx>=width) continue;
        float *p=src+(yy*width+xx)*ci;
        f4 *q=filter+((dy+radius)*(2*radius+1)+dx+radius)*ci*n;
        for(int k=0;k<ci;k++){
          float value=p[k]; f4 v=(f4){value,value,value,value};
          for(int j=0;j<n;j++)acc[j]+=v*q[k*n+j];
        }
      }
    }
    f4* out=(f4*)(dst+(h*width+w)*co);
    for(int j=0;j<n;j++)out[j]=last?acc[j]:__builtin_wasm_max_f32x4(acc[j],(f4){0,0,0,0});
  }
}
static void down(float *src,int w,int h,int ci){
  for(int i=0;i<h;i+=2)for(int j=0;j<w;j+=2)for(int k=0;k<ci;k++){
    float *p=src+((i*w+j)*ci+k);
    float l=__builtin_fmaxf(*p,p[ci]),r=__builtin_fmaxf(p[ci*w],p[ci*(w+1)]);
    z[((i/2)*(w/2)+j/2)*ci+k]=__builtin_fmaxf(l,r);
  }
}
static void merge(float* s,int w,int h,int lo,int hi){
  for(int i=0;i<h;i++)for(int j=0;j<w;j++){
    float* dst=z+((i*w+j)*(lo+hi));
    float* old=x+((i/2)*(w/2)+j/2)*lo;
    for(int k=0;k<lo;k++)dst[k]=old[k];
    for(int k=0;k<hi;k++)dst[lo+k]=s[(i*w+j)*hi+k];
  }
}
static void pair(float* in,float* out,int w,int h,int ci,int co){
  conv(in,y,w,h,ci,co,0);
  conv(y,out,w,h,co,co,0);
}
unsigned run(){
  cursor=parameters;
  pair(input,a,W,H,1,8);
  down(a,W,H,8); pair(z,b,W/2,H/2,8,16);
  down(b,W/2,H/2,16); pair(z,c,W/4,H/4,16,24);
  down(c,W/4,H/4,24); pair(z,x,W/8,H/8,24,32);
  merge(c,W/4,H/4,32,24);pair(z,x,W/4,H/4,56,24);
  merge(b,W/2,H/2,24,16);pair(z,x,W/2,H/2,40,16);
  merge(a,W,H,16,8);pair(z,x,W,H,24,8);
  conv(x,y,W,H,8,4,1);
  for(int i=0;i<N;i++){
    int label=0;
    for(int j=1;j<4;j++)if(y[4*i+j]>y[4*i+label])label=j;
    mask[i]=label;
  }
  return (unsigned)mask;
}
