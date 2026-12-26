import { execFileSync } from 'child_process'
export default async function (page, t) {
  const video = '/tmp/hungry player.mp4', py = (...a) => execFileSync('python3', a, { stdio: 'inherit' })
  try { py('-c', 'import numpy') } catch (e) { py('-m', 'pip', 'install', '-q', '--break-system-packages', 'numpy') }
  py(new URL('test-video.py', import.meta.url).pathname, video)
  await t.see('Is a Minecraft video cut?')
  await t.shot('start')
  await t.pick([video], () => t.tap('Pick a video'))
  await t.see(/Looking for cuts · /, 120000)
  await t.shot('looking')
  await t.see('1 cut', 300000)
  await t.see('0:12.0')
  await t.see('About 3.0 s of the game is missing')
  await t.shot('found')
  await t.tap('Save a copy with the cuts marked')
  await t.see(/^It’s in Movies|^It’s in Download/, 300000)
  await t.shot('saved')
}
