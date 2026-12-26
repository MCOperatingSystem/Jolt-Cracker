// SPDX-License-Identifier: GPL-3.0-or-later
import { h, fill, icon, phone, go, home, back, screen, confirm, toast, ib, button, card, head, row, progress, empty } from './kit/kit.js'
import { icons } from './kit/icons.js'

const clock = (s, exact) => { const m = Math.floor(s / 60); return `${m}:${(s - m * 60).toFixed(exact ? 1 : 0).padStart(exact ? 4 : 2, '0')}` }
const says = c => c.kind === 'jolt' ? c.missing >= .25 ? `About ${c.missing.toFixed(1)} s of the game is missing` : c.missing <= -.25 ? 'Footage from somewhere else' : 'The jolts don’t line up' : 'The picture jumps'
const seen = r => !r.hud ? 'Minecraft’s hunger bar wasn’t found, so only jumps in the picture could be checked.'
  : r.covered < .02 ? 'The hunger bar never shook, so only jumps in the picture could be checked.'
    : `The hunger bar and hearts vouch for ${Math.round(r.covered * 100)}% of the video. The rest was only checked for jumps in the picture.`

const main = h('div.gap')
function start() {
  fill(main, h('div.card.pad.gap', h('div.title', 'Is a Minecraft video cut?'),
    h('div', 'Pick a recording. Jolt Cracker reads how the hunger bar and the hearts shake, and finds where something was cut out, even when it looks seamless.'),
    button('Pick a video', async () => { const [f] = await phone.pick(['video/*']); if (f) look(f) }, { kind: 'wide', icon: 'movie' })),
  h('div.dim.side', 'It works best when the player is hungry (the hunger bar shakes) or has two hearts or less. The video stays on your phone.'))
}

function working(title) {
  const bar = progress(null), what = h('div', 'Starting…')
  const off = phone.on('progress', p => { what.textContent = p.what + (p.part ? ` · ${Math.round(p.part * 100)}%` : ''); bar.set(p.part) })
  phone.awake(true)
  return { el: h('div.card.pad.gap', h('div.title.cut', title), what, bar, h('div.dim', 'This takes about as long as the video. You can use other apps meanwhile.'),
    button('Stop', () => phone.call('stop'), { kind: 'tonal wide' })), end() { off(); phone.awake(false) } }
}

async function look(f) {
  const w = working(f.name)
  fill(main, w.el)
  try {
    const r = await phone.call('find', { path: f.path, name: f.name })
    start()
    if (r) result(r)
  } catch (e) { start(); throw e } finally { w.end() }
}

/** The scissors with a word under them, as a picture for the video. */
function mark(label, height) {
  const size = Math.max(24, Math.floor(height / 9)), font = Math.max(10, Math.floor(size / 4)), c = document.createElement('canvas'), x = c.getContext('2d')
  x.font = `bold ${font}px Roboto, sans-serif`
  const w = Math.max(size, Math.ceil(x.measureText(label).width)) + Math.floor(size / 3), hh = size + Math.floor(size / 3) + font
  c.width = w; c.height = hh
  x.fillStyle = 'rgba(0,0,0,.6)'
  const r = size / 6
  x.beginPath(); x.moveTo(r, 0); x.arcTo(w, 0, w, hh, r); x.arcTo(w, hh, 0, hh, r); x.arcTo(0, hh, 0, 0, r); x.arcTo(0, 0, w, 0, r); x.fill()
  x.fillStyle = '#fff'
  x.save(); x.translate((w - size * .8) / 2, size * .1); x.scale(size * .8 / 960, size * .8 / 960); x.translate(0, 960); x.fill(new Path2D(icons.content_cut)); x.restore()
  x.font = `bold ${font}px Roboto, sans-serif`; x.textAlign = 'center'; x.textBaseline = 'middle'
  x.fillText(label, w / 2, size + (hh - size) / 2)
  return c.toDataURL('image/png')
}

function result(r) {
  const n = r.cuts.length, note = h('div.mark', icon('content_cut'), h('span')), player = h('video', { controls: true, playsInline: true, preload: 'metadata', onerror: () => view.remove(),
    ontimeupdate: () => {
      const c = r.cuts.filter(c => player.currentTime >= c.time - .05 && player.currentTime < c.time + 2).pop()
      note.style.display = c ? '' : 'none'
      if (c) note.lastChild.textContent = c.label
    } })
  phone.stream('video?' + Date.now()).then(src => { player.src = src })
  note.style.display = 'none'
  const view = h('div.player', player, note), out = h('div')
  const save = async () => {
    const w = working('Saving with the cuts marked')
    fill(out, w.el)
    out.scrollIntoView({ behavior: 'smooth' })
    try {
      const saved = await phone.call('save', { marks: r.cuts.reduce((m, c) => ({ ...m, [c.label]: mark(c.label, r.height) }), {}) })
      fill(out, saved ? h('div.card.pad.gap.soft', h('div.title', 'Saved'), h('div', `It’s in ${saved.where}.`),
        h('div.buttons', button('Play', () => phone.view(saved), { icon: 'play_arrow' }), button('Share', () => phone.share({ uri: saved.uri, mime: saved.mime }), { kind: 'tonal', icon: 'share' }))) : ask())
    } catch (e) { fill(out, ask()); throw e } finally { w.end() }
  }
  const ask = () => n > 0 && button('Save a copy with the cuts marked', save, { kind: 'wide', icon: 'content_cut' })
  fill(out, ask())
  go(screen({ title: r.name, left: () => player.pause() }, view,
    h('div.sum', h('div.big', n ? `${n} cut${n === 1 ? '' : 's'}` : 'No cuts found'), h('div.dim', seen(r))),
    n > 0 && card(r.cuts.map(c => row({ icon: 'content_cut', name: clock(c.time, true), about: says(c), end: icon('play_arrow'), onclick() {
      player.currentTime = Math.max(0, c.time - 1.5)
      const p = player.play(); p && p.catch(() => {})
      view.scrollIntoView({ behavior: 'smooth' })
    } }))), out))
}

phone.on('shared', x => x.files && look(x.files[0]))
home(screen({ title: 'Jolt Cracker', big: true }, main))
start()
export const started = Promise.resolve()
