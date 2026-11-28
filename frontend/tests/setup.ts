// jsdom has no media playback: give HTMLMediaElement inert play/pause/load so speech code runs as in a browser
// where playback is allowed but silent. Tests that care about playback spy on these.
if (typeof HTMLMediaElement !== "undefined") {
  HTMLMediaElement.prototype.play = function play() { return Promise.resolve(); };
  HTMLMediaElement.prototype.pause = function pause() {};
  HTMLMediaElement.prototype.load = function load() {};
}
