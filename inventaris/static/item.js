(function(){const r=document.getElementById('item'),code=r.dataset.code,name=r.dataset.name,max=+r.dataset.max,q=document.getElementById('qty');if(!q)return;
const note=t=>{const m=document.getElementById('msg');m.textContent=t;m.className='flash err'};
document.getElementById('minus').onclick=()=>{q.value=Math.max(1,(+q.value||1)-1)};
document.getElementById('plus').onclick=()=>{q.value=Math.min(max,(+q.value||1)+1)};
function add(){const n=parseInt(q.value,10);if(!(n>0)){note('Jumlah harus lebih dari 0.');return false}
 const c=getCart(),x=c.find(i=>i.code===code);if((x?x.qty:0)+n>max){note('Total di daftar melebihi stok tersedia ('+max+').');return false}
 if(x){x.qty+=n;x.max=max}else c.push({code,name,qty:n,max,icon:r.dataset.icon});setCart(c);return true}
document.getElementById('go').onclick=()=>{if(add())location.href=r.dataset.req};
document.getElementById('more').onclick=()=>{if(add())location.href=r.dataset.list};
})();
