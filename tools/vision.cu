// NVRTC kernels. One block per query descriptor, lexicographic (distance,index).
extern "C" __global__ void hamming(const unsigned *q, const unsigned *bank,
                                  int n, int *result) {
    int t=threadIdx.x, i=blockIdx.x;
    unsigned first=~0u, second=~0u;
    for (int j=t;j<n;j+=128) {
        unsigned d=0;
        #pragma unroll
        for(int k=0;k<8;k++) d+=__popc(q[i*8+k]^bank[k*n+j]);
        unsigned key=(d<<22)|j;
        second=min(second,max(first,key));
        first=min(first,key);
    }
    __shared__ unsigned a[128], b[128];
    a[t]=first; b[t]=second;
    __syncthreads();
    for(int stride=64;stride;stride/=2) {
        if(t<stride){
            b[t]=min(min(b[t],b[t+stride]),max(a[t],a[t+stride]));
            a[t]=min(a[t],a[t+stride]);
        }
        __syncthreads();
    }
    if(t==0){
        result[i*3]=a[0]&0x3fffff;
        result[i*3+1]=a[0]>>22;
        result[i*3+2]=b[0]>>22;
    }
}

typedef unsigned char byte;
__device__ int mirror(int x,int n){
    return x<0 ? -x : (x<n ? x : 2*n-2-x);
}
__device__ int pixel(const byte *im,int w,int h,int x,int y){
    return im[mirror(y,h)*w+mirror(x,w)];
}
extern "C" __global__ void down(const byte *im,byte *out,int w,int h){
    int i=blockIdx.x*blockDim.x+threadIdx.x, nw=(w+1)/2;
    if(i>=nw*((h+1)/2)) return;
    int x=2*(i%nw),y=2*(i/nw);
    const int k[5]={1,4,6,4,1};
    int s=0;
    #pragma unroll
    for(int v=0;v<5;v++){
        #pragma unroll
        for(int u=0;u<5;u++) s+=k[u]*k[v]*pixel(im,w,h,x+u-2,y+v-2);
    }
    out[i]=(s+128)>>8;
}
__device__ int value(const byte *im,int w,int h,int x,int y,int kind){
    if(!kind) return pixel(im,w,h,x,y);
    if(x<0||x>=w||y<0||y>=h) return 0;
    int a=kind==1,b=kind==2;
    int sum=0;
    #pragma unroll
    for(int j=-1;j<=1;j++)
        sum+=(j==0?10:3)*(pixel(im,w,h,x+a+j*b,y+b+j*a)-pixel(im,w,h,x-a+j*b,y-b+j*a));
    return sum;
}
__device__ int interp(const byte *im,int w,int h,int x,int y,int4 wt,int kind){
    int s=wt.x*value(im,w,h,x,y,kind)+wt.y*value(im,w,h,x+1,y,kind)
        +wt.z*value(im,w,h,x,y+1,kind)+wt.w*value(im,w,h,x+1,y+1,kind);
    return kind ? (s+8192)>>14 : (s+256)>>9;
}
__device__ int4 weights(float u,float v){
    int a=__float2int_rn((1-u)*(1-v)*16384),b=__float2int_rn(u*(1-v)*16384);
    int c=__float2int_rn((1-u)*v*16384);
    return make_int4(a,b,c,16384-a-b-c);
}
__device__ float sum_block(float v,float *cache){
    int t=threadIdx.x;
    for(int s=16;s;s/=2) v+=__shfl_down_sync(0xffffffff,v,s);
    if(!(t%32)) cache[t/32]=v;
    __syncthreads();
    float r=(cache[0]+cache[1])+(cache[2]+cache[3]);
    __syncthreads();
    return r;
}
// Inverse compositional Lucas-Kanade, 21x21 patch, one 128-thread block per track.
extern "C" __global__ void lk(const byte *src,const byte *dst,int w,int h,
            const float2 *pts,float2 *next,int *status,int level,int last){
    int i=blockIdx.x,t=threadIdx.x;
    float px=pts[i].x/(1<<level),py=pts[i].y/(1<<level);
    float u=last?px:next[i].x*2,v=last?py:next[i].y*2;
    int x=__float2int_rd(px),y=__float2int_rd(py);
    if(x < -11||y < -11||x>=w+10||y>=h+10){
        if(!t){next[i]=make_float2(u,v);if(level==0)status[i]=0;}
        return;
    }
    int4 wt=weights(px-x,py-y);
    int gx[4],gy[4],ref[4];
    float xx=0,xy=0,yy=0;
    __shared__ float cache[4];
    #pragma unroll
    for(int k=0;k<4;k++){
        int p=t+k*128;
        if(p<441){
            int a=x+p%21-10,b=y+p/21-10;
            gx[k]=interp(src,w,h,a,b,wt,1); gy[k]=interp(src,w,h,a,b,wt,2);
            ref[k]=interp(src,w,h,a,b,wt,0);
            xx+=gx[k]*gx[k];xy+=gx[k]*gy[k];yy+=gy[k]*gy[k];
        }
    }
    xx=sum_block(xx,cache);xy=sum_block(xy,cache);yy=sum_block(yy,cache);
    float det=xx*yy-xy*xy;
    bool ok=det>0 && xx+yy-sqrtf((xx-yy)*(xx-yy)+4*xy*xy)>=0.0002f*441*1048576;
    float dx0=0,dy0=0;
    for(int it=0;ok && it<30;it++){
        int a=__float2int_rd(u),b=__float2int_rd(v);
        if(a< -11||b< -11||a>=w+10||b>=h+10){ok=false;break;}
        int4 q=weights(u-a,v-b);
        float bx=0,by=0;
        #pragma unroll
        for(int k=0;k<4;k++){
            int p=t+k*128;
            if(p<441){
                int d=interp(dst,w,h,a+p%21-10,b+p/21-10,q,0)-ref[k];
                bx+=d*gx[k];by+=d*gy[k];
            }
        }
        bx=sum_block(bx,cache);by=sum_block(by,cache);
        float dx=(xy*by-yy*bx)/det,dy=(xy*bx-xx*by)/det;
        u+=dx;v+=dy;
        if(dx*dx+dy*dy<=.0001f) break;
        if(it && fabsf(dx+dx0)<.01f && fabsf(dy+dy0)<.01f){u-=dx*.5f;v-=dy*.5f;break;}
        dx0=dx;dy0=dy;
    }
    if(!t){
        next[i]=make_float2(u,v);
        if(level==0) status[i]=ok && u>=-11 && v>=-11 && u<w+10 && v<h+10;
    }
}
