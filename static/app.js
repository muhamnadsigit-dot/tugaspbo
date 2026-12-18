// Helper keranjang peminjaman (disimpan di localStorage HP)
const CART_KEY = 'inv_cart';
function getCart(){try{return JSON.parse(localStorage.getItem(CART_KEY))||[]}catch(e){return[]}}
function setCart(c){localStorage.setItem(CART_KEY,JSON.stringify(c));badge()}
function badge(){const b=document.getElementById('cartBadge');if(b)b.textContent=getCart().length}
function el(t,c,txt){const e=document.createElement(t);if(c)e.className=c;if(txt!==undefined)e.textContent=txt;return e}
document.addEventListener('DOMContentLoaded',badge);
