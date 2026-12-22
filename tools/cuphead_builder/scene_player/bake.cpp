// Host-side mesh rasterizer. Two samples per axis for 400x240 scanout.
#include <bits/stdc++.h>
using namespace std;
struct V {double x,y,u,v;};
struct Frame {int g,n,x,y,w,h;vector<unsigned> pixels;};
int main(){
 ifstream in("geo"); vector<Frame> frames;
 string name,last;int g,n,nv,nt,W=0,H=0;vector<unsigned> texture;
 while(in>>g>>n>>name>>nv>>nt){
  if(nv<3||nv>65536||nt<1||nt>65536||name.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_-")!=string::npos)return 1;
  if(name!=last){
   ifstream f(name,ios::binary);f.read((char*)&W,4).read((char*)&H,4);
   if(!f||W<1||W>8192||H<1||H>8192)return 2;
   texture.resize(W*H);if(!f.read((char*)texture.data(),4*W*H))return 3;last=name;
  }
  vector<V> v(nv);double l=9999,r=-9999,t=9999,b=-9999;
  for(auto &p:v){
   if(!(in>>p.x>>p.y>>p.u>>p.v)||abs(p.x)>8192||abs(p.y)>8192)return 4;
   l=min(l,p.x);r=max(r,p.x);t=min(t,p.y);b=max(b,p.y);
  }
  int x=floor(l),y=floor(t),w=ceil(r)-x,h=ceil(b)-y;
  if(w<=0||h<=0||w>1024||h>1024)return 5;
  vector<unsigned> buf(4*w*h);
  for(int j=0;j<nt;j++){
   int ia,ib,ic;if(!(in>>ia>>ib>>ic))return 6;
   V a=v.at(ia),d=v.at(ib),c=v.at(ic);
   double det=(d.x-a.x)*(c.y-a.y)-(c.x-a.x)*(d.y-a.y);
   if(abs(det)<1e-7)continue;
   for(int q=max(0,int(2*(min({a.y,d.y,c.y})-y)));q<2*(max({a.y,d.y,c.y})-y);q++)
   for(int p=max(0,int(2*(min({a.x,d.x,c.x})-x)));p<2*(max({a.x,d.x,c.x})-x);p++){
    double X=x+p*.5+.25-a.x,Y=y+q*.5+.25-a.y;
    double u=(X*(c.y-a.y)-Y*(c.x-a.x))/det,z=(Y*(d.x-a.x)-X*(d.y-a.y))/det,k=1-u-z;
    if(min({u,z,k})< -1e-7)continue;
    int tx=clamp(int(a.u*k+d.u*u+c.u*z),0,W-1),ty=H-1-clamp(int(a.v*k+d.v*u+c.v*z),0,H-1);
    buf[q*2*w+p]=texture[ty*W+tx];
   }
  }
  Frame f{g,n,x,y,w,h,{}};
  for(int q=0;q<h;q++)for(int p=0;p<w;p++){
   int R=0,G=0,B=0,A=0;
   for(int i:{0,1,2*w,2*w+1}){
    unsigned col=buf[4*q*w+2*p+i],a=col>>24;
    R+=(col&255)*a;G+=((col>>8)&255)*a;B+=((col>>16)&255)*a;A+=a;
   }
   f.pixels.push_back(A?R/A|((G/A)<<8)|((B/A)<<16)|(unsigned(A/4)<<24):0);
  }
  frames.push_back(move(f));
 }
 stable_sort(frames.begin(),frames.end(),[](auto&a,auto&b){return tie(a.g,a.n)<tie(b.g,b.n);});
 ofstream out("romfs/scenes.bin",ios::binary);int count=frames.size();out.write((char*)&count,4);
 for(auto& f:frames){
  int header[]={f.g,f.n,f.x,f.y,f.w,f.h};
  out.write((char*)header,24).write((char*)f.pixels.data(),f.w*f.h*4);
 }
 return out?0:7;
}
