/* Shared browser + video drawing. All tracking data is local, in source pixels. */
const ink='#101c29',warm='#f6f2e7', pop='#f35a2f', mint='#64f9d4';
const S=spec.study;
const posters=S.stills.map(s=>{let im=new Image();im.src=s.url;return im});
const groupNames=['找问题','听原话','拆动作','做对比','测一测'];
const chapter={
 open:[0,'转体卷腹','从哪儿回收？'],watch:[0,'先看一遍','原速示范'],
 intro:[1,'下放时','要到底吗？'],sync:[1,'不需要','下到底'],
 slow:[2,'慢放一半','看肩膀'],locate:[2,'这个点','跟着双肩走'],
 down:[2,'跟着亮点','看下放'],turn:[2,'就在这儿','方向变了'],
 split:[3,'前后两帧','放一起看'],pair:[3,'下放前','和折返点'],
 limit:[3,'移动轨迹','不等于发力'],hide:[4,'关掉标记','你来判断'],
 prompt:[4,'看准时机','按下暂停'],test:[4,'就在这次','试着暂停'],answer:[4,'你停在','这里了吗？']
};
function project(frame,layout){
 const wide=layout==='wide',m=wide?732/480:1.5,top=wide?0:84;
 return {x:0,y:wide?180:147,scale:m,top,w:480,h:wide?418:450,view:[0,top,wide?732:720,wide?638:675]}
}
function paint(canvas,media,f,layout,enabled=true){
 const wide=layout==='wide',w=wide?1280:720,h=wide?720:1280;
 const ratio=window.hq?1.5:1;
 if(canvas.width!==w*ratio || canvas.height!==h*ratio){canvas.width=w*ratio;canvas.height=h*ratio}
 const c=canvas.getContext('2d',{alpha:false});
 c.setTransform(ratio,0,0,ratio,0,0);c.imageSmoothingQuality='high';
 const e=eventAt(f)||spec.events[0],k=e.mode,[g,line1,line2]=e.heading||chapter[k],p=project(f,layout);
 const q=Math.min(1,(f-e.start)/12),ease=1-(1-q)**3,t=(f-e.start)/(e.end-e.start);
 const box=(x,y,a,b,color,r=0)=>{c.fillStyle=color;c.beginPath();c.roundRect(x,y,a,b,r);c.fill()};
 function txt(str,x,y,size,color,weight=700,anchor='left',max=widthSafe()){
   c.textAlign=anchor;c.textBaseline='middle';c.font=weight+' '+size+'px "Arial","Microsoft YaHei","PingFang SC",sans-serif';c.fillStyle=color;
   c.fillText(str,x,y,max)
 }
 function widthSafe(){return 1000}
 function line(arr,color,width=2,dash=[]){
   if(arr.length<2)return;
   c.save();c.strokeStyle=color;c.lineWidth=width;c.lineJoin='round';c.lineCap='round';c.setLineDash(dash);
   c.beginPath();for(const [x,y] of arr)c.lineTo(x,y);c.stroke();c.restore()
 }
 function dot(x,y,r,color){c.fillStyle=color;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fill()}
 function pin(x,y,r=10){
   c.save();c.shadowBlur=8;c.shadowColor='#111a';dot(x,y,r+4,ink);dot(x,y,r,mint);
   c.shadowBlur=0;c.strokeStyle='#fff';c.lineWidth=2.5;
   c.beginPath();c.arc(x,y,r+13+3*Math.sin(f*.13),0,Math.PI*2);c.stroke();c.restore();
 }
 const bw=p.view[2],bh=p.view[3],bt=p.top;
 box(0,0,w,h,ink);
 const pair=k==='pair'||k==='split';
 if(pair&&posters.every(im=>im.complete&&im.naturalWidth)){
   for(let j=0;j<2;j++){
     const x=j*bw/2,im=posters[j],iw=bw/2-1,sy=182,sh=416,sw=iw*sh/bh;
     const sx=Math.min(480-sw,Math.max(0,S.stills[j].point[0]-sw*.51));
     c.drawImage(im,sx,sy,sw,sh,x,bt,iw,bh);
     const [u,v]=S.stills[j].point,px=x+iw*(u-sx)/sw,py=bt+bh*(v-sy)/sh;
     if(enabled){line([[x+8,py],[x+iw-8,py]],'#fff',2,[6,7]);pin(px,py)}
     box(x+16,bt+bh-68,iw-32,49,ink,8);
     txt(j?'B   折返点':'A   下放前',x+iw/2,bt+bh-43,25,j?mint:warm,700,'center');
   }
 }else{
   c.drawImage(media,p.x,p.y,p.w,p.h,...p.view);
   if(enabled&&!hidden(e,f)){
     const [ax,ay]=position(e,f);
     const mx=ax*p.scale,my=(ay-p.y)*p.scale+bt;
     let trail=[];
     for(let i=Math.max(e.start,f-32);i<=f;i+=1){
       const [x,y]=position(e,i);trail.push([x*p.scale,(y-p.y)*p.scale+bt])
     }
     if(k!=='open'){
       line(trail,ink,8);line(trail,mint,4);
       if(['turn','answer','down'].includes(k)){
         const sy=(S.trace[S.turn][1]-p.y)*p.scale+bt;
         line([[18,sy],[bw-15,sy]],'#ffffffcc',2,[7,9]);
       }
     }
     pin(mx,my,k==='open'?8:11);
     if(['locate','turn','answer'].includes(k)){
       const x=Math.max(20,mx-203), y=my-100;
       line([[mx-16,my-17],[mx-50,y+22],[x+70,y+22]],ink,5);
       line([[mx-16,my-17],[mx-50,y+22],[x+70,y+22]],mint,2.5);
       box(x,y,130,44,ink,6);txt(k==='locate'?'双肩中点':'折返区间',x+65,y+23,22,mint,700,'center');
     }
   }
 }
 if(wide){
   let gr=c.createLinearGradient(0,0,0,132);gr.addColorStop(0,'#080f1da6');gr.addColorStop(1,'#0000');
   box(0,0,bw,132,gr)
 }
 const tx=wide?24:25,ty=wide?26:21;
 box(tx,ty,44,43,pop,9);
 line([[tx+10,ty+29],[tx+21,ty+14],[tx+33,ty+28]],warm,4);
 txt(S.series,tx+57,ty+22,26,'#fff');txt('/  '+S.episode,tx+182,ty+22,22,'#fff',600);
 const tag=k==='sync'?'同期原声':k==='test'||k==='watch'?'原速回放':pair?'定帧对照':
  k==='open'?'动作观察':['turn','answer'].includes(k)?'折返复盘':k==='hide'||k==='intro'||k==='prompt'?'原速示范':'0.5× 慢放';
 box(bw-166,ty,142,43,ink,22);txt(tag,bw-95,ty+22,20,mint,700,'center',127);
 const panelX=wide?732:0,panelY=wide?0:853;
 box(panelX,panelY,w-panelX,h-panelY,warm);
 let ox=wide?774:34,oy=wide?60:902;
 txt('0'+(g+1),ox,oy,26,pop,800);txt('/  05',ox+40,oy,22,'#52646b',500);
 txt(groupNames[g],ox+127,oy,23,ink,700);
 txt(spec.title,w-38,oy,22,ink,600,'right');
 const big=wide?68:53;
 txt(line1,ox,oy+(wide?103:86)+8*(1-ease),big,ink,800,'left',wide?458:373);
 txt(line2,ox,oy+(wide?187:153)+8*(1-ease),big,pop,800,'left',wide?458:373);
 const gx=wide?ox:423,gy=wide?335:991,gw=wide?465:261,gh=wide?164:121;
 const lowest=Math.max(...S.trace.map(p=>p[1])),highest=Math.min(...S.trace.map(p=>p[1]));
 const pts=S.trace.map((p,i)=>[gx+gw*i/(S.trace.length-1),gy+20+(p[1]-highest)*(gh-40)/(lowest-highest||1)]);
 const tracking=['down','turn','limit','locate','slow','answer','pair','split'].includes(k);
 if(tracking&&enabled){
   let idx=k==='down'?Math.floor(t*S.turn):k==='turn'||k==='answer'?Math.min(pts.length-1,S.turn+Math.floor(Math.max(0,t-.29)*40)):
     k==='limit'?Math.min(pts.length-1,8+Math.floor((f-e.start)/2)):k==='locate'||k==='slow'?Math.round((pts.length-1)*t):pts.length-1;
   if(['slow','locate'].includes(k)){
     const pos=e.keys.map(z=>z[2]),mini=Math.min(...pos),delta=Math.max(...pos)-mini;
     pts.splice(0,pts.length,...pos.map((y,i)=>[gx+i*gw/(pos.length-1),gy+20+(gh-40)*(y-mini)/(delta||1)]));
     idx=Math.min(pts.length-1,f-e.start)
   }
   for(let j=0;j<4;j++)line([[gx,gy+gh*j/3],[gx+gw,gy+gh*j/3]],'#c9ceca',1,[3,6]);
   if(!['slow','locate'].includes(k)){
     let x=pts[S.window[0]][0];box(x,gy,pts[S.window[1]][0]-x,gh,'#ef5b2623',6)
   }
   line(pts,'#d2cec3',5);line(pts.slice(0,idx+1),ink,5);
   const [xx,yy]=pts[idx];dot(xx,yy,11,pop);dot(xx,yy,4,warm);
   txt('双肩中点 · 画面高度',gx,gy-20,wide?20:17,ink,600,'left',gw);
   txt('时间  →',gx+gw,gy+gh+20,17,'#516269',500,'right')
 }else{
   const text={open:'看完再试一次',watch:'先看动作，不看答案',intro:'原声摘录',sync:'谭成义 · 原声',hide:'下一轮，自己判断',prompt:'准备暂停',test:'看准就停'}[k]||'对照示范';
   box(gx,gy,gw,gh,ink,16);
   const len=wide?34:20;
   for(let i=0;i<len;i++){
     const point=Math.max(0,Math.min(spec.frames-1,f+i-Math.floor(len*.55)));
     const v=6+((S.envelope||[])[point]||0)*.38;
    box(gx+20+i*(gw-40)/(len-1)-2,gy+gh*.32-v/2,4,v,i/(len-1)<t?mint:'#5a6a70',2)
   }
   txt(text,gx+gw/2,gy+gh*.72,wide?29:21,warm,700,'center',gw-20)
 }
 const foot=wide?600:1164;
 txt(e.note,ox,foot,wide?27:26,ink,700,'left',w-ox-30);
 let xx=ox,ww=w-xx-38;
 const ranges=[0,...['intro','slow','split','hide'].map(s=>spec.events.find(x=>x.mode===s).start),spec.frames];
 const offset=wide?641:1203;
 for(let i=0;i<5;i++){
   let unit=ww/5,part=Math.max(0,Math.min(1,(f+1-ranges[i])/(ranges[i+1]-ranges[i])));
   box(xx+unit*i,offset,unit-5,5,'#d3d3cb',2);
   if(part)box(xx+unit*i,offset,(unit-5)*part,5,pop,2)
 }
 txt(S.credit,ox,offset+39,wide?18:19,'#52646b',500);
 txt('AI 旁白',w-40,offset+39,18,'#52646b',600,'right');
 const sub=spec.captions.find(([a,b])=>f>=a&&f<b);
 const sy=wide?638:759;
 box(0,sy,bw,wide?82:94,ink);
 const caption=sub?sub[2]:k==='test'?'看准折返点，按下暂停':k==='answer'?'回放核对，允许几帧误差':'';
 txt(caption,bw/2,sy+(wide?41:47),wide?34:35,sub?warm:mint,700,'center',bw-44);
}
