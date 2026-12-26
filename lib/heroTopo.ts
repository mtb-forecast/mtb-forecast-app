// Curvas de nível do hero escuro (perfil, admin): mesmo desenho em todas as páginas.
const TOPO_SVG = `
<svg xmlns='http://www.w3.org/2000/svg' width='900' height='500' viewBox='0 0 900 500'>
  <g fill='none' stroke='%236d745f' stroke-opacity='.16' stroke-width='1.3'>
    <path d='M750,80 C820,120 870,200 850,300 C830,400 760,450 670,440 C580,430 520,370 530,280 C540,190 620,100 700,80 Z'/>
    <path d='M750,40 C840,90 910,190 885,310 C860,430 775,490 670,475 C565,460 490,385 505,275 C520,165 620,60 715,42 Z'/>
    <path d='M750,115 C800,148 835,215 818,295 C800,375 743,415 668,406 C593,397 548,346 556,276 C564,206 630,138 692,118 Z'/>
    <path d='M750,150 C782,172 802,228 788,292 C774,355 728,386 668,378 C608,370 574,326 580,272 C586,218 636,170 682,155 Z'/>
  </g>
</svg>`.replace(/\s+/g, ' ').trim()
export const TOPO_URI = `url("data:image/svg+xml,${encodeURIComponent(TOPO_SVG)}")`
