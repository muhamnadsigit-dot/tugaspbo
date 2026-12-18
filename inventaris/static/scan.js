(function(){
const $=id=>document.getElementById(id);let scanner=null;
const FMT=()=>{const F=Html5QrcodeSupportedFormats;return [F.CODE_128,F.CODE_39,F.EAN_13,F.QR_CODE]};
function msg(t,c){const m=$('msg');m.textContent=t||'';m.className=t?'flash '+(c||'err'):''}
async function lookup(code){if(!code.trim())return;try{const r=await fetch('/m/api/item/'+encodeURIComponent(code.trim()));const j=await r.json();
 if(!j.ok){msg(j.error);return}location.href='/m/items/'+encodeURIComponent(j.item.code)}catch(e){msg('Gagal menghubungi server.')}}
$('btn-code').onclick=()=>lookup($('code').value);
$('code').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();lookup($('code').value)}});
let t=null;$('q').addEventListener('input',()=>{clearTimeout(t);t=setTimeout(async()=>{const q=$('q').value.trim(),l=$('list');l.replaceChildren();if(q.length<2)return;
 const j=await (await fetch('/m/api/items?q='+encodeURIComponent(q))).json();
 j.items.forEach(it=>{const a=el('a','irow');a.href='/m/items/'+encodeURIComponent(it.code);const g=el('div','grow');g.append(el('b','',it.name),el('small','','Stok: '+it.available+' Unit'));a.append(g);l.appendChild(a)});
 if(!j.items.length)l.appendChild(el('p','muted','Tidak ada hasil.'))},300)});

function explain(e){const s=String(e&&(e.name||e.message)||e);
 if(/NotAllowed|Permission|denied/i.test(s))return 'Izin kamera ditolak/diblokir ('+s+'). Buka Chrome → ⋮ → Setelan → Setelan situs → Kamera → izinkan situs ini, lalu muat ulang. Atau pakai tombol "Foto Barcode" di bawah.';
 if(/NotFound|no camera/i.test(s))return 'Kamera tidak ditemukan di perangkat ('+s+'). Pakai "Foto Barcode" atau input manual.';
 if(/NotReadable|TrackStart|in use/i.test(s))return 'Kamera sedang dipakai aplikasi lain ('+s+'). Tutup aplikasi kamera lalu coba lagi.';
 return 'Kamera tidak dapat dibuka ('+s+'). Pastikan dibuka di aplikasi Chrome (bukan browser dalam WhatsApp), atau pakai "Foto Barcode".'}

async function stop(){if(scanner){try{await scanner.stop()}catch(e){}try{scanner.clear()}catch(e){}scanner=null}$('scan-t').textContent='Mulai Scan'}
$('btn-scan').onclick=async()=>{if(scanner)return stop();
 if(!window.isSecureContext){msg('Kamera live butuh HTTPS. Gunakan tombol "Foto Barcode" di bawah (tanpa HTTPS), atau jalankan server dengan HTTPS=1.');return}
 if(typeof Html5Qrcode==='undefined'){msg('Library scanner gagal dimuat. Pakai "Foto Barcode" atau input manual.');return}
 try{scanner=new Html5Qrcode('reader',{formatsToSupport:FMT(),verbose:false,experimentalFeatures:{useBarCodeDetectorIfSupported:true}});
  $('scan-t').textContent='Hentikan';msg('');
  const cfg={fps:10,qrbox:{width:260,height:120}},ok=async txt=>{await stop();lookup(txt)};
  try{await scanner.start({facingMode:'environment'},cfg,ok,()=>{})}
  catch(e1){const cams=await Html5Qrcode.getCameras();if(!cams.length)throw e1;await scanner.start(cams[cams.length-1].id,cfg,ok,()=>{})}}
 catch(e){await stop();msg(explain(e))}};

// Cadangan: ambil foto barcode dengan kamera bawaan HP (tidak butuh HTTPS / izin kamera di browser)
$('btn-photo').onclick=()=>$('photo').click();
$('photo').onchange=async ev=>{const f=ev.target.files[0];if(!f)return;msg('Membaca barcode...','ok');
 try{let txt=null;
  if('BarcodeDetector' in window){try{const d=new BarcodeDetector({formats:['code_128','code_39','ean_13','qr_code']});const r=await d.detect(await createImageBitmap(f));if(r.length)txt=r[0].rawValue}catch(e){}}
  if(!txt){const s=new Html5Qrcode('reader-file',{formatsToSupport:FMT(),verbose:false});txt=await s.scanFile(f,false)}
  msg('');lookup(txt)}
 catch(e){msg('Barcode tidak terbaca. Foto lebih dekat, lurus, dan terang (barcode memenuhi frame), atau pakai input manual.')}
 finally{ev.target.value=''}};
})();
