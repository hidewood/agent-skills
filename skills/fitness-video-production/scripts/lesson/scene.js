/* All positions are in the uncropped video's pixel coordinates. */
const lime='#d2fc63', paper='#f6f8f5', slate='#10191d', muted='#aec1c4';
const pad=n=>('0'+n).slice(-2);
function eventAt(frame){return spec.events.find(e=>frame>=e.start && frame<e.end)}
function hidden(e,frame){return !e || (e.hide||[]).some(([a,b])=>a<=frame && frame<b)}
function position(e,f){
  let i=e.keys.findIndex(k=>k[0]>f);
  if(i===0)return e.keys[0].slice(1);
  if(i<0)return e.keys.at(-1).slice(1);
  let a=e.keys[i-1],b=e.keys[i],t=(f-a[0])/(b[0]-a[0]);
  return a.slice(1).map((x,j)=>x+t*(b[j+1]-x));
}
function project(frame,layout){
  const [x,y,w,h]=spec.crops[layout],wide=layout==='wide';
  const scale=wide?840/w:720/w;
  return {x,y,w,h,scale,top:wide?0:80,view:[0,wide?0:80,wide?840:720,wide?630:735]};
}
function paint(canvas,media,frame,layout,enabled=true){
  const W=layout==='wide'?1280:720,H=layout==='wide'?720:1280,wide=W>H;
  if(canvas.width!==W||canvas.height!==H){canvas.width=W;canvas.height=H}
  const c=canvas.getContext('2d',{alpha:false});
  const box=(x,y,w,h,color,r=0)=>{c.fillStyle=color;c.beginPath();c.roundRect(x,y,w,h,r);c.fill()};
  const label=(s,x,y,size,color=paper,bold=600,align='left',limit=W)=>{
    c.textAlign=align;c.textBaseline='middle';c.font=bold+' '+size+'px "Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif';
    c.fillStyle=color;c.fillText(s,x,y,limit);
  };
  const p=project(frame,layout), e=eventAt(frame), index=spec.events.indexOf(e), blocked=hidden(e,frame);
  const a=position(e||spec.events[0],frame), [cx,cy]=a;
  box(0,0,W,H,slate);
  c.drawImage(media,p.x,p.y,p.w,p.h,...p.view);
  function stroke(draw,width,color,shade=true){
    c.save();c.lineWidth=width;c.lineCap='round';c.strokeStyle=color;
    if(shade){c.shadowColor='#000a';c.shadowBlur=5;c.shadowOffsetY=2}
    c.beginPath();draw();c.stroke();c.restore();
  }
  if(enabled && !blocked){
    c.save();c.beginPath();c.rect(...p.view);c.clip();
    const px=(cx-p.x)*p.scale,py=(cy-p.y)*p.scale+p.top;
    let t=Math.min(1,(frame-e.start+1)/9);
    c.globalAlpha=Math.min(1,t*3,(e.end-frame)/3);
    if(e.kind==='ring'){
      let r=e.radius*p.scale;
      const ring=()=>c.arc(px,py,r,-2.0,-2.0+Math.PI*2*(1-Math.pow(1-t,3)));
      stroke(ring,8,'#142122a8');stroke(ring,4.8,lime,false);
      if(t>=1){
        const q=1+(frame%30)/30*0.18;c.globalAlpha*=1-(frame%30)/30;
        stroke(()=>c.arc(px,py,r*q,0,Math.PI*2),2.5,lime,false);
      }
    }else{
      let x=px+(a[2]-cx)*p.scale*t,y=py+(a[3]-cy)*p.scale*t;
      c.save();c.setLineDash([12,10]);const line=()=>{c.moveTo(px,py);c.lineTo(x,y)};
      stroke(line,8,'#10202391');stroke(line,4,lime,false);c.restore();
      for(const [u,v] of [[px,py],[x,y]]){
        stroke(()=>c.arc(u,v,10,0,Math.PI*2),4,lime);
        box(u-4,v-4,8,8,slate,4)
      }
    }
    c.restore()
  }
  const cap=spec.captions.find(([a,b])=>frame>=a&&frame<b);
  const bottom=wide?630:815;
  box(0,bottom,wide?840:720,90,'#070f12');
  label(cap?cap[2]:'',wide?420:360,bottom+44,wide?38:36,paper,700,'center',wide?780:670);
  const ox=wide?874:30;
  box(ox,wide?42:25,7,30,lime,2);label(spec.title,ox+21,wide?57:40,29,paper,700,'left',230);
  label('动作观察',wide?1246:690,wide?57:40,22,muted,500,'right');
  const ix=wide?874:26,iy=wide?264:936,iw=wide?374:312,ih=wide?270:250;
  const tx=wide?ox:366, ty=wide?125:959;
  const active=e||spec.events[Math.max(0,spec.events.findLastIndex(m=>m.start<=frame))];
  const k=spec.events.indexOf(active);
  label(pad(k+1)+'   /   '+pad(spec.events.length),tx,ty,21,lime,700);
  label(active.label,tx,ty+62,wide?49:43,paper,700,'left',wide?370:325);
  label(blocked&&e?'画面遮挡，暂隐圈注':active.note,tx,ty+(wide?471:129),wide?27:24,muted,500,'left',wide?372:318);
  const sx=(a.length===4?(cx+a[2])/2:cx), sy=(a.length===4?(cy+a[3])/2:cy);
  const sw=Math.min(spec.width,spec.height*iw/ih,(active.kind==='line'?5.1:4.25)*active.radius),sh=sw*ih/iw;
  c.save();c.beginPath();c.roundRect(ix,iy,iw,ih,14);c.clip();
  c.drawImage(media,Math.max(0,Math.min(spec.width-sw,sx-sw/2)),Math.max(0,Math.min(spec.height-sh,sy-sh/2)),sw,sh,ix,iy,iw,ih);
  c.restore();
  box(ix+12,iy+12,101,34,'#0b151be6',6);label('局部放大',ix+62,iy+29,17,paper,600,'center');
  const left=wide?ox:30,total=wide?374:660,yy=wide?673:1230;
  spec.events.forEach((ev,i)=>{
    let w=total/spec.events.length-6,x=left+i*(w+6);
    box(x,yy,w,5,'#36494e',2);
    let part=Math.min(1,Math.max(0,(frame+1-ev.start)/(ev.end-ev.start)));
    if(part)box(x,yy,part*w,5,lime,2)
  });
}
