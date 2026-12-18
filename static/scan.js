(function(){
const $=id=>document.getElementById(id);let scanner=null,cur=null;
function msg(t,c){const m=$('msg');m.textContent=t||'';m.className=t?'flash '+(c||'err'):''}
function show(it){cur=it;$('res').hidden=false;$('r-name').textContent=it.name+' ('+it.code+')';
 $('r-info').textContent=[it.category,'Kondisi: '+it.condition,'Tersedia: '+it.available+' dari '+it.total].filter(Boolean).join(' • ');
 $('r-desc').textContent=it.description||'';const q=$('r-qty');q.value=it.available>0?1:0;q.max=it.available;
 $('r-add').disabled=it.available<=0;if(it.available<=0)msg('Stok barang ini sedang habis.','err');else msg('');}
async function lookup(code){if(!code.trim())return;try{const r=await fetch('/m/api/item/'+encodeURIComponent(code.trim()));const j=await r.json();
 if(!j.ok){$('res').hidden=true;msg(j.error);return}show(j.item)}catch(e){msg('Gagal menghubungi server.')}}
$('btn-code').onclick=()=>lookup($('code').value);
$('code').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();lookup($('code').value)}});
let t=null;$('q').addEventListener('input',()=>{clearTimeout(t);t=setTimeout(async()=>{const q=$('q').value.trim();const l=$('list');l.replaceChildren();if(q.length<2)return;
 const j=await (await fetch('/m/api/items?q='+encodeURIComponent(q))).json();
 j.items.forEach(it=>{const b=el('button','btn sec block',it.name+' • sisa '+it.available);b.type='button';b.onclick=()=>show(it);l.appendChild(b)});
 if(!j.items.length)l.appendChild(el('p','muted','Tidak ada hasil.'))},300)});
$('r-add').onclick=()=>{if(!cur)return;let n=parseInt($('r-qty').value,10);
 if(!(n>0)){msg('Jumlah harus lebih dari 0.');return}if(n>cur.available){msg('Jumlah melebihi stok tersedia ('+cur.available+').');return}
 const c=getCart(),x=c.find(i=>i.code===cur.code);
 if(x){if(x.qty+n>cur.available){msg('Total di daftar melebihi stok tersedia.');return}x.qty+=n}else c.push({code:cur.code,name:cur.name,qty:n,max:cur.available});
 setCart(c);msg(cur.name+' ditambahkan ke daftar.','ok');$('res').hidden=true};
async function stop(){if(scanner){try{await scanner.stop();scanner.clear()}catch(e){}scanner=null}$('btn-scan').textContent='📷 Mulai Scan';}
$('btn-scan').onclick=async()=>{if(scanner){return stop()}
 if(!window.isSecureContext){msg('Kamera butuh HTTPS atau localhost. Pakai input manual, atau jalankan server dengan HTTPS=1 (lihat README).');return}
 if(typeof Html5Qrcode==='undefined'){msg('Library scanner gagal dimuat. Pakai input manual.');return}
 try{const F=Html5QrcodeSupportedFormats;scanner=new Html5Qrcode('reader',{formatsToSupport:[F.CODE_128,F.CODE_39,F.EAN_13,F.QR_CODE],verbose:false});
  $('btn-scan').textContent='⏹ Hentikan';
  await scanner.start({facingMode:'environment'},{fps:10,qrbox:{width:260,height:120}},async txt=>{await stop();lookup(txt)},()=>{})}
 catch(e){scanner=null;$('btn-scan').textContent='📷 Mulai Scan';msg('Kamera tidak dapat dibuka. Izinkan akses kamera di browser, atau pakai input manual.')}};
})();
