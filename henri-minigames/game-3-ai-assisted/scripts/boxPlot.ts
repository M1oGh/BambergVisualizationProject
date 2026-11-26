// Small window in the bottom right corner of the map for the average view: a full box plot of how all users sized the
// hovered area, with the player's own result marked. The axis shows the resize factor (each click level is a factor of
// `step`, so the axis is linear in levels and labelled in factors).
import { G3AreaStats } from "./api.js";
import { Vote } from "./quizAverage.js";

const SVG_W = 190;
const X0 = 14; // plot area, in svg units
const X1 = SVG_W - 14;
const ROW_Y = 50; // centre line of the box
const BOX_H = 24;
const DOT_Y = 82; // first row of the individual guesses
const AXIS_Y = 104;

export class BoxPlot {
  private title: HTMLElement;
  private svg: SVGElement;
  private note: HTMLElement;
  private votes = false; // quiz rounds: the window shows vote bars instead of a box plot

  // `box` is the container element (with .boxplot-title, svg and .boxplot-note inside); `step` is the size factor
  // of one click level.
  constructor(private box: HTMLElement, private step: number) {
    this.title = box.querySelector<HTMLElement>(".boxplot-title")!;
    this.svg = box.querySelector<SVGElement>("svg")!;
    this.note = box.querySelector<HTMLElement>(".boxplot-note")!;
    this.clear();
  }

  // Shows or hides the whole window.
  setVisible(visible: boolean) {
    this.box.hidden = !visible;
  }

  // Switches between the box plot (resized areas) and vote bars (quiz rounds).
  setVotes(votes: boolean) {
    this.votes = votes;
  }

  // Back to the empty state, e.g. when the mouse is over no area.
  clear() {
    this.title.textContent = this.votes ? "How players voted" : "Spread of guesses";
    this.svg.innerHTML = "";
    this.note.textContent = this.votes ? "Hover an area to see what all users chose for it." : "Hover an area to see how all users sized it.";
  }

  // Draws the vote bars of one area in a quiz round: one bar per option with its share, the winner in bold, and the
  // player's own pick and the right answer (levels) flagged beside their rows.
  showVotes(name: string, vote: Vote | null, userLevel: number | null, answer: number | null) {
    this.title.textContent = name;
    if (!vote) {
      this.svg.innerHTML = "";
      this.note.textContent = "No guesses for this area yet.";
      return;
    }
    const BAR_X = 50;
    const BAR_W = 74;
    const parts: string[] = [];
    vote.options.forEach((o, i) => {
      const y = 12 + i * 34;
      const winner = o === vote.winner;
      const barW = Math.max(1, o.share * BAR_W);
      parts.push(`<text class="bp-tick" x="0" y="${y + 13}"${winner ? ' font-weight="700"' : ""}>${o.label}</text>`);
      parts.push(`<rect class="bp-box" x="${BAR_X}" y="${y}" width="${barW}" height="18"${winner ? "" : ' opacity="0.55"'}/>`);
      parts.push(`<text class="bp-tick" x="${BAR_X + barW + 4}" y="${y + 13}">${Math.round(o.share * 100)}%</text>`);
      const flags = [
        ...(userLevel === o.level ? ['<tspan class="bp-you-label">you</tspan>'] : []),
        ...(answer === o.level ? ['<tspan class="bp-real-label">answer</tspan>'] : []),
      ];
      if (flags.length) parts.push(`<text x="${SVG_W}" y="${y + 13}" text-anchor="end">${flags.join(" ")}</text>`);
    });
    this.svg.innerHTML = parts.join("");
    this.note.textContent = `n = ${vote.n} \u00B7 majority: ${vote.winner.label.toLowerCase()} (${Math.round(vote.agreement * 100)}%)`;
  }

  // Draws the box plot of one area. `userLevel` is the player's own centered level and `realLevel` the centered level
  // of the real-data warp (each null if unknown). All levels are centered, so a factor of 1 is the average size change.
  show(name: string, stats: G3AreaStats | undefined, userLevel: number | null, realLevel: number | null) {
    this.title.textContent = name;
    if (!stats || stats.n === 0) {
      this.svg.innerHTML = "";
      this.note.textContent = "No guesses for this area yet.";
      return;
    }
    const factor = (level: number) => Math.pow(this.step, level);
    const fmt = (level: number) => `×${factor(level).toFixed(2)}`;
    const values = stats.values;
    const all = [...values, ...(userLevel === null ? [] : [userLevel]), ...(realLevel === null ? [] : [realLevel])];
    let lo = Math.min(...all) - 0.6;
    let hi = Math.max(...all) + 0.6;
    if (hi - lo < 3) {
      const mid = (hi + lo) / 2;
      lo = mid - 1.5;
      hi = mid + 1.5;
    }
    const x = (level: number) => X0 + ((level - lo) / (hi - lo)) * (X1 - X0);

    const parts: string[] = [];
    // axis with ticks at powers of two (x0.5, x1, x2 ...)
    parts.push(`<line class="bp-axis" x1="${X0}" y1="${AXIS_Y}" x2="${X1}" y2="${AXIS_Y}"/>`);
    for (let k = -6; k <= 6; k++) {
      const level = (k * Math.LN2) / Math.log(this.step);
      if (level < lo || level > hi) continue;
      const label = k >= 0 ? `×${2 ** k}` : `×${(2 ** k).toString()}`;
      parts.push(`<line class="bp-axis" x1="${x(level)}" y1="${AXIS_Y}" x2="${x(level)}" y2="${AXIS_Y + 4}"/>`);
      parts.push(`<text class="bp-tick" x="${x(level)}" y="${AXIS_Y + 14}" text-anchor="middle">${label}</text>`);
    }

    // individual guesses, stacked where several players chose the same level
    const rows = new Map<number, number>();
    for (const v of values) {
      const row = rows.get(v) ?? 0;
      rows.set(v, row + 1);
      parts.push(`<circle class="bp-dot" cx="${x(v)}" cy="${DOT_Y - Math.min(row, 4) * 4.5}" r="2"/>`);
    }

    // box, median and whiskers (Tukey: furthest guesses within 1.5 IQR of the box; the rest are outliers)
    if (stats.q1_level_centered !== null && stats.q3_level_centered !== null) {
      const q1 = stats.q1_level_centered;
      const q3 = stats.q3_level_centered;
      const iqr = q3 - q1;
      const inside = values.filter((v) => v >= q1 - 1.5 * iqr && v <= q3 + 1.5 * iqr);
      const wLo = Math.min(...inside);
      const wHi = Math.max(...inside);
      parts.push(`<line class="bp-whisker" x1="${x(wLo)}" y1="${ROW_Y}" x2="${x(q1)}" y2="${ROW_Y}"/>`);
      parts.push(`<line class="bp-whisker" x1="${x(q3)}" y1="${ROW_Y}" x2="${x(wHi)}" y2="${ROW_Y}"/>`);
      for (const w of [wLo, wHi]) {
        parts.push(`<line class="bp-whisker" x1="${x(w)}" y1="${ROW_Y - 6}" x2="${x(w)}" y2="${ROW_Y + 6}"/>`);
      }
      for (const v of values.filter((v) => !inside.includes(v))) {
        parts.push(`<circle class="bp-outlier" cx="${x(v)}" cy="${ROW_Y}" r="3"/>`);
      }
      parts.push(
        `<rect class="bp-box" x="${x(q1)}" y="${ROW_Y - BOX_H / 2}" width="${Math.max(1, x(q3) - x(q1))}" height="${BOX_H}"/>`
      );
      parts.push(`<line class="bp-median" x1="${x(stats.median_level_centered)}" y1="${ROW_Y - BOX_H / 2}" x2="${x(stats.median_level_centered)}" y2="${ROW_Y + BOX_H / 2}"/>`);
    }
    // the average shown on the map (trimmed mean)
    const mx = x(stats.trimmed_mean_level_centered);
    parts.push(`<path class="bp-mean" d="M ${mx} ${ROW_Y - BOX_H / 2 - 9} l 4 5 l -4 5 l -4 -5 z"/>`);
    // the player's own result
    if (userLevel !== null) {
      const ux = x(userLevel);
      parts.push(`<line class="bp-you" x1="${ux}" y1="${ROW_Y - BOX_H / 2 - 4}" x2="${ux}" y2="${AXIS_Y}"/>`);
      parts.push(`<text class="bp-you-label" x="${ux}" y="${ROW_Y - BOX_H / 2 - 12}" text-anchor="${ux > SVG_W - 30 ? "end" : "middle"}">you</text>`);
    }
    // where the real-data warp lies (solid red, labelled above the axis)
    if (realLevel !== null) {
      const rx = x(realLevel);
      const flip = rx > SVG_W - 34;
      parts.push(`<line class="bp-real" x1="${rx}" y1="${ROW_Y - BOX_H / 2 - 4}" x2="${rx}" y2="${AXIS_Y}"/>`);
      parts.push(`<text class="bp-real-label" x="${rx + (flip ? -3 : 3)}" y="${AXIS_Y - 4}" text-anchor="${flip ? "end" : "start"}">real</text>`);
    }
    this.svg.innerHTML = parts.join("");

    const iqrText =
      stats.q1_level_centered !== null && stats.q3_level_centered !== null
        ? `IQR ${fmt(stats.q1_level_centered)} to ${fmt(stats.q3_level_centered)}`
        : "IQR needs 4+ guesses";
    const realText = realLevel === null ? "" : `\nreal (sqrt count) ${fmt(realLevel)}`;
    this.note.textContent = `n = ${stats.n} · median ${fmt(stats.median_level_centered)}\n${iqrText}${realText}`;
  }
}
