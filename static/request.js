(function(){
const box=document.getElementById('cart');
function draw(){const c=getCart();box.replaceChildren();
 if(!c.length){box.appendChild(el('p','muted','Daftar kosong. Scan barang dulu.'));return}
 c.forEach((x,i)=>{const r=el('div','cartrow');const n=el('div','n',x.name+' ('+x.code+')');
  const q=document.createElement('input');q.type='number';q.min=1;q.max=x.max||999;q.value=x.qty;
  q.onchange=()=>{const v=parseInt(q.value,10);if(v>0){c[i].qty=v;setCart(c)}else q.value=x.qty};
  const d=el('button','btn danger','✕');d.type='button';d.onclick=()=>{c.splice(i,1);setCart(c);draw()};
  r.append(n,q,d);box.appendChild(r)})}
draw();
document.getElementById('reqform').addEventListener('submit',()=>{document.getElementById('cart_json').value=JSON.stringify(getCart().map(x=>({code:x.code,qty:x.qty})))});
})();
