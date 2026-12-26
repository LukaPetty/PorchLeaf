/* Every picture here is drawn in code: the logo, the weather and the camera scenes. No photos, no video.
   Only fixed text from this file is ever turned into a drawing, never anything a person typed. */
const draw = markup => document.importNode(new DOMParser().parseFromString(markup, 'image/svg+xml').documentElement, true);
const NS = 'xmlns="http://www.w3.org/2000/svg"';

// The logo: a house with a leaf cut out of it. The leaf is a real hole, so the color behind it shows through.
export const houseLeaf = () => draw(`<svg ${NS} class="house-leaf" viewBox="10 10 80 80" aria-hidden="true"><path fill-rule="evenodd" d="M50 16L84 44V78a6 6 0 0 1-6 6H22a6 6 0 0 1-6-6V44ZM36 72C32 52 44 40 66 42C68 64 54 76 36 72Z"/><path d="M32.55 73.62L52.55 52.62A2 2 0 0 1 55.45 55.38L35.45 76.38A2 2 0 0 1 32.55 73.62Z"/></svg>`);
const SKIES = ['clear', 'part', 'cloudy', 'rain', 'snow', 'storm', 'fog'];
export const skyName = sky => ({clear: 'Clear', part: 'Partly cloudy', cloudy: 'Cloudy', rain: 'Rain', snow: 'Snow', storm: 'Storm', fog: 'Fog'})[sky] || 'Cloudy';
export function sky(kind, night = false) {
  const k = SKIES.includes(kind) ? kind : 'cloudy', open = k === 'clear' || k === 'part';
  return draw(`<svg ${NS} class="sky" viewBox="0 0 180 180" aria-hidden="true">`
    + (open && !night ? '<g fill="#ffd23f"><circle cx="90" cy="74" r="37"/><circle class="spin" cx="90" cy="74" r="56" stroke="#ffd23f" stroke-width="14" stroke-dasharray="1 34.18" stroke-linecap="round" fill="none"/></g>' : '')
    + (open && night ? '<path fill="#fff6c8" d="M102 21a50 50 0 1 0 39 72 53 53 0 0 1-39-72Z"/>' : '')
    + (k !== 'clear' && k !== 'fog' ? '<path class="drift" fill="#fff" d="M52 124a25 25 0 0 1 4-49 37 37 0 0 1 70 9 21 21 0 0 1 4 40Z"/>' : '')
    + '<g fill="none" stroke="#174567" stroke-width="7" stroke-linecap="round">'
    + (k === 'rain' ? '<path d="M54 136l-12 26m48-26-12 26m48-26-12 26"/>' : k === 'snow' ? '<path d="M48 142v1m31 16v1m32-16v1m30 16v1"/>' : k === 'fog' ? '<path d="M24 73h96M46 99h108M30 125h92"/>' : '') + '</g>'
    + (k === 'storm' ? '<path d="M94 92l-30 46h24l-6 38 40-58H98l10-26Z" fill="#ffd23f" stroke="#17130a" stroke-width="4"/>' : '') + '</svg>');
}

const SCENES = {
  gate: `<path fill="#82cbff" d="M0 0h640v400H0z"/><circle cx="120" cy="86" r="42" fill="#ffe07a"/><path fill="#50ad79" d="M0 260q170-90 340-40t300-20v200H0z"/><path fill="#e8d3ac" d="M270 400l40-150h60l70 150z"/>
    <g fill="#fff6e0"><path d="M0 236h270v12H0zM0 280h270v12H0zM400 236h240v12H400zM400 280h240v12H400z"/><path d="M20 214h16v100H20zM74 214h16v100H74zM128 214h16v100h-16zM182 214h16v100h-16zM236 214h16v100h-16zM420 214h16v100h-16zM474 214h16v100h-16zM528 214h16v100h-16zM582 214h16v100h-16z"/></g>
    <path fill="#d65242" d="M262 196h18v124h-18zM392 196h18v124h-18z"/><path fill="#1f6447" d="M520 90a58 66 0 1 1 1 0z" transform="translate(40 110)"/><path fill="#6b4a42" d="M552 190h16v60h-16z"/>`,
  garden: `<path fill="#ffa387" d="M0 0h640v400H0z"/><circle cx="500" cy="92" r="44" fill="#ffe07a"/><path fill="#50ad79" d="M0 210q200-60 640-10v200H0z"/><path fill="#8a5a3c" d="M60 270h520l40 40H20zM20 330h600l30 50H-10z"/>
    <g fill="#1f6447"><circle cx="110" cy="272" r="20"/><circle cx="190" cy="272" r="20"/><circle cx="270" cy="272" r="20"/><circle cx="430" cy="272" r="20"/><circle cx="510" cy="272" r="20"/><circle cx="90" cy="334" r="26"/><circle cx="200" cy="334" r="26"/><circle cx="470" cy="334" r="26"/><circle cx="570" cy="334" r="26"/></g>
    <g fill="#ffd23f"><circle cx="104" cy="266" r="6"/><circle cx="274" cy="268" r="6"/><circle cx="436" cy="266" r="6"/><circle cx="96" cy="326" r="8"/><circle cx="476" cy="328" r="8"/></g><path fill="#fff0cd" d="M40 120h90v92H40z"/><path fill="#d65242" d="M28 124l57-46 57 46z"/>`,
  workshop: `<path fill="#a895ee" d="M0 0h640v400H0z"/><path fill="#7a66c4" d="M0 300h640v100H0z"/><path fill="#fff0cd" d="M70 60h150v110H70z"/><path fill="#82cbff" d="M82 72h58v86H82zM150 72h58v86h-58z"/><path fill="#b9774d" d="M330 220h270v22H330zM350 242h20v96h-20zM560 242h20v96h-20z"/>
    <path fill="#17130a" d="M360 60h200v10H360zM360 120h200v10H360z"/><path fill="#d65242" d="M380 82h34v38h-34z"/><path fill="#ffd23f" d="M424 92h46v28h-46z"/><path fill="#50ad79" d="M486 76h26v44h-26z"/><circle cx="420" cy="200" r="20" fill="#ffd23f"/><path fill="#253a66" d="M470 176h70v44h-70z"/>`
};
const WHO = {
  person: '<g class="walker"><circle cx="320" cy="196" r="22" fill="#f1c39b"/><path d="M290 300v-52a30 30 0 0 1 60 0v52z" fill="#ffd23f"/><path d="M298 300h16v56h-16zM326 300h16v56h-16z" fill="#253a66"/></g>',
  animal: '<g class="walker"><path d="M270 330v-34q0-20 22-20h50l8-20 12 16h14l6-14 6 34q0 18-18 20v18h-12v-18h-60v18z" fill="#17130a"/><path d="M272 300q-34-4-28-44" stroke="#17130a" stroke-width="10" fill="none" stroke-linecap="round"/></g>',
  package: '<g><path d="M286 290h76v60h-76z" fill="#c98d56"/><path d="M286 306h76v10h-76z" fill="#fff0cd"/></g>'
};
export const SCENE_NAMES = Object.keys(SCENES);
export function scene(name, who = '') {
  return draw(`<svg ${NS} class="scene" viewBox="0 0 640 400" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${SCENES[SCENE_NAMES.includes(name) ? name : 'gate']}${Object.hasOwn(WHO, who) ? WHO[who] : ''}</svg>`);
}
