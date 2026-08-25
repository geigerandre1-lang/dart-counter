import { describe, expect, it } from "vitest";
import {
  autodartsSignature,
  dartFromAutodartsSegment,
  isAutodartsTakeout,
  normalizeAutodartsUrl,
  parseAutodartsState,
} from "./autodarts.js";

describe("autodarts", () => {
  it("normalizes Board Manager URLs to origin:3180", () => {
    expect(normalizeAutodartsUrl("192.168.1.20")).toBe("http://192.168.1.20:3180");
    expect(normalizeAutodartsUrl("http://127.0.0.1:3180/api/state")).toBe("http://127.0.0.1:3180");
    expect(normalizeAutodartsUrl("")).toBe("");
  });

  it("maps T20, DBull and Miss", () => {
    expect(dartFromAutodartsSegment({ name: "T20", number: 20, multiplier: 3 })).toEqual({
      segment: 20,
      multiplier: 3,
      name: "T20",
    });
    expect(dartFromAutodartsSegment({ name: "DBull", number: 25, multiplier: 2 })).toEqual({
      segment: 25,
      multiplier: 2,
      name: "DBull",
    });
    expect(dartFromAutodartsSegment({ name: "Miss", number: 0, multiplier: 0 })).toEqual({
      segment: 0,
      multiplier: 1,
      name: "Miss",
    });
  });

  it("parses Board Manager /api/state throws", () => {
    const state = parseAutodartsState({
      status: "Throw",
      event: "Throw",
      throws: [
        { segment: { name: "S20", number: 20, multiplier: 1 } },
        { segment: { name: "T19", number: 19, multiplier: 3 } },
      ],
    });
    expect(state.throws).toHaveLength(2);
    expect(autodartsSignature(state.throws)).toBe("20x1,19x3");
    expect(isAutodartsTakeout({ event: "Takeout", status: "Takeout", throws: [] })).toBe(true);
  });
});
