// Shared playback clock and the animation loop that redraws every registered view.
import type {Settings} from './engine';

type Frame = (clock: number, st: Settings) => void;

export const player = {
  clock: 0,
  playing: false,
  settings: {sync: true, follow: true, trail: true, mode: 'body', speed: 1} as Settings,
  views: new Set<Frame>(),
  clockListeners: new Set<(t: number, playing: boolean) => void>(),
  last: 0,
  redraw() { this.views.forEach(v => v(this.clock, this.settings)); },
  notify() { this.clockListeners.forEach(l => l(this.clock, this.playing)); },
  setClock(t: number) { this.clock = Math.max(0, t); this.redraw(); this.notify(); },
  toggle() {
    this.playing = !this.playing; this.last = 0; this.notify();
    if (this.playing) requestAnimationFrame(tick);
  },
};

let lastNotify = 0;
function tick(ts: number) {
  if (!player.playing) return;
  const dt = player.last ? (ts - player.last) / 1000 : 0;
  player.last = ts;
  player.clock += dt * player.settings.speed;
  player.redraw();
  if (ts - lastNotify > 100) { lastNotify = ts; player.notify(); }  // slider and clock text at 10 Hz
  requestAnimationFrame(tick);
}

addEventListener('resize', () => player.redraw());
