(function(){
const box=document.getElementById('cart');
function draw(){const c=getCart();box.replaceChildren();
 if(!c.length){box.appendChild(el('p','muted','Daftar kosong. Pilih atau scan barang dulu.'));return}
 c.forEach((x,i)=>{const r=el('div','cartrow');const th=el('div','thumb',x.icon||'📦');th.style.cssText='width:44px;height:44px;font-size:1.4rem';
  const n=el('div','grow');n.append(el('b','',x.name),el('small','',x.code+(x.max?' • maks '+x.max:'')));
  const st=el('div','stepper'),m=el('button','','−'),p=el('button','','+'),q=document.createElement('input');
  m.type=p.type='button';q.type='number';q.value=x.qty;q.min=1;if(x.max)q.max=x.max;
  const set=v=>{v=Math.max(1,Math.min(x.max||999,v||1));c[i].qty=v;q.value=v;setCart(c)};
  m.onclick=()=>set(x.qty-1);p.onclick=()=>set(x.qty+1);q.onchange=()=>set(parseInt(q.value,10));
  st.append(m,q,p);const d=el('button','xbtn','✕');d.type='button';d.onclick=()=>{c.splice(i,1);setCart(c);draw()};
  r.append(th,n,st,d);box.appendChild(r)})}
draw();
document.getElementById('reqform').addEventListener('submit',()=>{document.getElementById('cart_json').value=JSON.stringify(getCart().map(x=>({code:x.code,qty:x.qty})))});
})();
