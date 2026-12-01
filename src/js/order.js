// The kinship sequence. Each line is a run; '*' matches every figure of a notebook in its own order.
export const order = `
refraction-* baseball-seam-equation-01 calculator-01
sphere-01 sphere-02 solving-for-u-and-v-01 transformed-sphere-01 super-ellipsoid-01
disk-01 disk-02 transformed-disk-01 super-toroid-01 torus-01 torus-02 torus-04 torus-03 transformed-torus-01
cylinder-01 cylinder-02 transformed-cylinder-01 trimmed-transformed-cone-01 transformed-cone-01 transformed-open-cone-01 rectangle-01 transformedrectangle-2-01
super-ellipse-01 superellipsoid-01 superhyperboloid-01 supertoroid-01 torus-2-01 spotlightfalloff-* beckmann-mdf-plot-01
blinn-mdf-plot-*
gaussian-mdf-plot-*
trowbridge-reitz-plot-*
cosine-plot-* asymetric-mdf-plot-01
cosine-gaussian-2d-plots-* polarplot-01 2ddensityplots-01
pixel-kernal-density-* gaussianfun-01 ellipticalweightedaveragefilter-*
filters-* sinc-roots-01
splines-*
exp-* utility-effects-02 utility-effects-04 utility-effects-05 utility-effects-06 utility-effects-07 bias-gain-01 c-schlick-bias-gain-01
utility-effects-08 utility-effects-12 utility-effects-13 utility-effects-14 utility-effects-10 utility-effects-11 utility-effects-03 quantize-notes-* quantized-01 utilityfunctions-01 angular-detents-*
ease-in-ease-out-* ease-modulo-*
sinusoid-2-01 biasgainsinusoid-* radial-distortion-01 utility-effects-09 utility-effects-01
waver-01 sin-gif-01 waver-04 abs-sin-01 waver-05 sin-squared-gif-01 waver-02 gain-sin-01 waver-06 artwork-01 waver-03
funhousemirror-* sinusoid-01
loop-basis-plots-*
loop2d-* perlin-plots-* loop-plots-*
registered-raw-images-01
`;
export function arrange(figs) {
  const left = new Map(figs.map((f) => [f.id, f]));
  const out = [];
  for (const w of order.trim().split(/\s+/)) {
    const hits = w.endsWith('*')
      ? [...left.values()].filter((f) => f.id.startsWith(w.slice(0, -1)) && /^\d\d$/.test(f.id.slice(w.length - 1)))
      : left.has(w) ? [left.get(w)] : (console.warn('order: no figure', w), []);
    for (const f of hits) { out.push(f); left.delete(f.id); }
  }
  if (left.size) console.warn('order: unplaced', [...left.keys()]);
  return [...out, ...left.values()];
}
