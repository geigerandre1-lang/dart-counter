import {
  cricketNumbers,
  currentLegRound,
  formatVisit,
  lastVisitForPlayer,
  type MatchState,
  type PlayerLegState,
} from "@shared/index";
import { cricketGameLabel } from "../lib/labels";
import LivePlayerName from "./LivePlayerName";

interface Props {
  state: MatchState;
}

function PlayerCard({
  state,
  index,
  compact,
}: {
  state: MatchState;
  index: number;
  compact?: boolean;
}) {
  const player = state.config.players[index];
  const leg = state.currentLeg?.players[index];
  if (!player || !leg) return null;
  const active = state.currentLeg?.currentPlayerIndex === index && state.status === "playing";
  const last = lastVisitForPlayer(state, player.id);
  const game = state.config.gameType;
  const knocked = (state.currentLeg?.knockedPlayerIds ?? []).includes(player.id);

  return (
    <article
      className={`relative overflow-hidden rounded-3xl border px-4 py-3 transition ${
        knocked
          ? "border-crimson bg-crimson/15"
          : active
            ? "border-amber-glow bg-amber-glow/10 shadow-glow"
            : "border-white/10 bg-ink-800/80"
      } ${leg.eliminated ? "opacity-45" : ""}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <LivePlayerName
            player={player}
            nameClassName="text-xs font-bold uppercase tracking-[0.2em] text-white/50"
            teamClassName="text-[10px] font-bold uppercase tracking-[0.18em] text-amber-glow/80"
          />
          <Headline
            game={game}
            leg={leg}
            compact={compact}
            knocked={knocked}
            hideScore={game === "cricket" && state.config.cricket.scoring === "noScore"}
          />
        </div>
        <div className="shrink-0 text-right">
          <p className="text-[10px] font-black uppercase tracking-[0.2em] text-slate-500">Stand</p>
          <StandingsFigures state={state} index={index} compact />
        </div>
      </div>
      {knocked && (
        <p className="mt-2 text-xs font-black uppercase tracking-[0.2em] text-crimson">Auf 0!</p>
      )}
      {game === "cricket" && !compact && <CricketMarks state={state} player={leg} />}
      <p className="mt-2 min-h-[1.25rem] text-sm text-white/45">
        {last
          ? `Letzte Aufnahme: ${last.bust ? "Bust" : last.kind === "total" ? last.total : formatVisit(last.darts)}${
              last.shanghai ? " · Shanghai!" : ""
            }`
          : " "}
      </p>
    </article>
  );
}

function Headline({
  game,
  leg,
  compact,
  knocked,
  hideScore,
}: {
  game: MatchState["config"]["gameType"];
  leg: PlayerLegState;
  compact?: boolean;
  knocked?: boolean;
  hideScore?: boolean;
}) {
  if (game === "x01") {
    return (
      <p className={`num-display text-amber-glow ${compact ? "text-5xl" : "kiosk-score"}`}>
        {leg.remaining}
      </p>
    );
  }
  if (game === "cricket") {
    if (hideScore) return null;
    return <p className="num-display text-5xl text-amber-glow sm:text-7xl">{leg.cricketScore}</p>;
  }
  if (game === "elimination") {
    return (
      <p className={`num-display ${knocked ? "text-crimson" : "text-amber-glow"} ${compact ? "text-5xl" : "text-5xl sm:text-7xl"}`}>
        {leg.remaining}
      </p>
    );
  }
  if (game === "clock") {
    const t = leg.clockFinished ? "Fertig" : leg.nextTarget === 25 ? "Bull" : String(leg.nextTarget);
    return <p className="num-display text-5xl text-amber-glow sm:text-7xl">{t}</p>;
  }
  return (
    <div>
      <p className="num-display text-5xl text-amber-glow sm:text-7xl">{leg.shanghaiScore}</p>
      <p className="mt-1 text-sm font-bold uppercase tracking-widest text-slate-400">Ziel {leg.nextTarget}</p>
    </div>
  );
}

function CricketMarkGlyph({ marks }: { marks: number }) {
  if (marks <= 0) return null;
  return (
    <svg className="cricket-glyph" viewBox="0 0 32 32" aria-hidden>
      {marks >= 3 ? <circle cx="16" cy="16" r="11.6" /> : null}
      {marks >= 1 ? <line x1="10" y1="22" x2="22" y2="10" /> : null}
      {marks >= 2 ? <line x1="10" y1="10" x2="22" y2="22" /> : null}
    </svg>
  );
}

function CricketMarks({ state, player }: { state: MatchState; player: PlayerLegState }) {
  const targets = cricketNumbers(state.config.cricket);
  return (
    <div className="mt-3 grid grid-cols-7 gap-1 sm:grid-cols-7">
      {targets.map((n) => {
        const marks = player.marks[String(n)] ?? 0;
        return (
          <div
            key={n}
            className={`rounded-xl px-1 py-2 text-center ${
              marks >= 3 ? "bg-amber-glow/20 text-amber-glow" : "bg-black/30 text-white/70"
            }`}
          >
            <div className="text-[10px] font-bold uppercase">{n === 25 ? "Bull" : n}</div>
            <div className="mt-1 flex justify-center">
              <CricketMarkGlyph marks={marks} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

function CricketBoard({ state }: { state: MatchState }) {
  const targets = cricketNumbers(state.config.cricket);
  const players = state.config.players ?? [];
  const n = Math.max(1, players.length);
  const scoring = state.config.cricket.scoring ?? "normal";
  const showScore = scoring !== "noScore";
  const active = state.currentLeg?.currentPlayerIndex ?? 0;

  return (
    <div className="cricket-board flex min-h-0 flex-1 flex-col overflow-hidden rounded-3xl border border-white/10 bg-ink-800/80">
      <div
        className="grid min-h-0 flex-1"
        style={{
          gridTemplateColumns: `minmax(3.2rem, 0.7fr) repeat(${n}, minmax(0, 1fr))`,
          gridTemplateRows: `auto repeat(${targets.length}, 1px minmax(0, 1fr))`,
        }}
      >
        <div className="flex items-end justify-center px-1 pb-2 text-[10px] font-black uppercase tracking-[0.2em] text-slate-500">
          {cricketGameLabel(scoring)}
        </div>
        {players.map((player, index) => {
          const leg = state.currentLeg?.players[index];
          const throwing = index === active && state.status === "playing";
          const last = lastVisitForPlayer(state, player.id);
          return (
            <div
              key={player.id || index}
              className={`flex min-w-0 flex-col items-center justify-end border-l border-white/20 px-1 py-2 text-center ${
                throwing ? "bg-amber-glow/15" : ""
              }`}
            >
              <LivePlayerName
                player={player}
                nameClassName={`truncate text-[11px] font-bold uppercase tracking-[0.16em] sm:text-xs ${
                  throwing ? "text-amber-glow" : "text-slate-300"
                }`}
                teamClassName="truncate text-[10px] font-bold uppercase tracking-[0.14em] text-amber-glow/70"
              />
              {showScore && (
                <div className="num-display cricket-score mt-1 text-amber-glow">{leg?.cricketScore ?? 0}</div>
              )}
              <div className="mt-0.5 min-h-[1rem] truncate text-[10px] text-white/40">
                {last ? formatVisit(last.darts) : " "}
              </div>
            </div>
          );
        })}
        {targets.map((target) => (
          <CricketTargetRow key={target} state={state} target={target} players={n} active={active} />
        ))}
      </div>
    </div>
  );
}

function CricketTargetRow({
  state,
  target,
  players,
  active,
}: {
  state: MatchState;
  target: number;
  players: number;
  active: number;
}) {
  const allClosed = Array.from({ length: players }, (_, index) => {
    return (state.currentLeg?.players[index]?.marks[String(target)] ?? 0) >= 3;
  }).every(Boolean);
  const strike =
    "relative after:pointer-events-none after:absolute after:inset-x-0 after:top-1/2 after:h-[2px] after:-translate-y-1/2 after:bg-white/45 after:content-['']";

  return (
    <>
      <div className="col-span-full h-px bg-white/40" />
      <div
        className={`cricket-num flex items-center justify-center font-display ${
          allClosed ? `text-slate-500 ${strike}` : "text-white"
        }`}
      >
        {target === 25 ? "Bull" : target}
      </div>
      {Array.from({ length: players }, (_, index) => {
        const marks = state.currentLeg?.players[index]?.marks[String(target)] ?? 0;
        const closed = marks >= 3;
        const throwing = index === active && state.status === "playing";
        return (
          <div
            key={`${target}-${index}`}
            className={`cricket-mark ${
              throwing && !allClosed ? "bg-amber-glow/10" : ""
            } ${allClosed ? `text-slate-500 ${strike}` : closed ? "text-amber-glow" : "text-white/80"}`}
          >
            <CricketMarkGlyph marks={marks} />
          </div>
        );
      })}
    </>
  );
}

function StandingsFigures({
  state,
  index,
  compact,
}: {
  state: MatchState;
  index: number;
  compact?: boolean;
}) {
  const showSets = state.config.setsToWin > 1;
  const sets = state.setsWon[index] ?? 0;
  const legs = state.legsWon[index] ?? 0;
  const num = compact ? "text-2xl sm:text-3xl" : "standings-num";
  if (showSets) {
    return (
      <p className="leading-none">
        <span className={`num-display text-white ${num}`}>{sets}</span>
        <span className="ml-1 text-[10px] font-bold uppercase tracking-widest text-slate-500">Sätze</span>
        <span className="mx-1.5 text-slate-600">·</span>
        <span className={`num-display text-amber-glow ${num}`}>{legs}</span>
        <span className="ml-1 text-[10px] font-bold uppercase tracking-widest text-slate-500">Legs</span>
      </p>
    );
  }
  return (
    <p className="leading-none">
      <span className={`num-display text-amber-glow ${num}`}>{legs}</span>
      <span className="ml-1 text-[10px] font-bold uppercase tracking-widest text-slate-500">Legs</span>
    </p>
  );
}

/** Always-visible match score: legs (and sets) for every player. */
export function StandingsStrip({ state, className = "" }: Props & { className?: string }) {
  const players = state.config.players ?? [];
  const n = Math.max(1, players.length);
  return (
    <div className={`border-b border-white/10 bg-black/25 px-3 py-2 sm:px-4 landscape:lg:col-span-2 ${className}`}>
      <div
        className="grid gap-2"
        style={{ gridTemplateColumns: `repeat(${Math.min(n, 4)}, minmax(0, 1fr))` }}
      >
        {players.map((player, index) => (
          <div key={player.id || index} className="min-w-0 rounded-2xl bg-ink-800 px-3 py-2 text-center">
            <LivePlayerName
              player={player}
              nameClassName="truncate text-[11px] font-bold uppercase tracking-[0.18em] text-slate-400"
              teamClassName="truncate text-[10px] font-bold uppercase tracking-[0.16em] text-amber-glow/80"
            />
            <div className="mt-1">
              <StandingsFigures state={state} index={index} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function Scoreboard({ state }: Props) {
  const round = currentLegRound(state);
  if (state.config.gameType === "cricket") {
    return (
      <div className="flex min-h-0 flex-col overflow-hidden p-2 sm:p-3">
        <CricketBoard state={state} />
      </div>
    );
  }
  return (
    <div className="scroll-thin flex min-h-0 flex-col gap-3 overflow-auto p-3 sm:p-4">
      <div className="flex items-baseline justify-center gap-3 rounded-2xl bg-ink-800 px-4 py-3">
        <span className="text-xs font-black uppercase tracking-[0.35em] text-slate-400">Runde</span>
        <span className="font-display text-5xl leading-none text-amber-glow sm:text-6xl">{round}</span>
      </div>
      {(state.config.players ?? []).map((_, i) => (
        <PlayerCard key={state.config.players[i]?.id ?? i} state={state} index={i} />
      ))}
    </div>
  );
}
