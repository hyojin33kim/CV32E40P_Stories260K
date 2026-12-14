// Local arithmetic candidates, not an upstream GPU policy/ABI.
package r1_numeric_pkg;
 function automatic logic [31:0] e4m3(input logic [7:0] c);
  logic [31:0] u;int e,m,s;
  e=int'(c[6:3]);m=int'(c[2:0]);u=0;s=0;
  if(e!=0) u=(32'(e+120)<<23)|(32'(m)<<20);
  else if(m!=0) begin
   for(int b=0;b<3;b++) if((m&(1<<b))!=0)s=b;
   u=(32'(118+s)<<23)|((32'(m)<<(23-s))&32'h7fffff);
  end
  if(c[6:0]==127)u=32'h7fc00000;
  return {c[7],u[30:0]};
 endfunction
 function automatic logic [31:0] e8m0(input logic [7:0] c);
  return c==0 ? 32'h00400000 : {1'b0,c,23'b0};
 endfunction
 function automatic logic [15:0] bf16(input logic [31:0] u);
  logic [31:0] v;
  if(u[30:23]==255 && u[22:0]!=0)return u[31:16]|16'h40;
  v=u+32'h7fff+{31'b0,u[16]};return v[31:16];
 endfunction
 function automatic logic finite32(input logic [31:0] u);
  return u[30:23]!=255;
 endfunction
 function automatic logic [31:0] max32(input logic [31:0] a,b);
  if(a[30:0]==0 && b[30:0]==0)return {a[31]&b[31],31'b0};
  if(a[31]!=b[31])return a[31] ? b : a;
  if(a[31])return a[30:0]<b[30:0] ? a : b;
  return a[30:0]>b[30:0] ? a : b;
 endfunction
endpackage
