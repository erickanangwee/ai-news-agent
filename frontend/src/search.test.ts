// Unit tests: search is pure functions over an array, so no browser is needed.
import { describe, expect, it } from "vitest";
import { searchStories, searchTerms, splitMatches } from "./search";
import { story } from "./testStories";

const deepseek = story({ id: 1, headline: "DeepSeek ships agents", summary: "Open weights." });
const euAct = story({ id: 2, headline: "EU AI Act delayed", summary: "Officials said more time is needed." });
const find = (query: string) =>
  searchStories([deepseek, euAct], searchTerms(query)).map((r) => r.article.id);

describe("searchStories", () => {
  it("needs every word, in any order and any field", () => {
    expect(find("weights deepseek")).toEqual([1]);
    expect(find("deepseek delayed")).toEqual([]);
  });

  it("ignores case and searches the source name", () => {
    expect(find("DEEPSEEK")).toEqual([1]);
    expect(find("example")).toEqual([1, 2]);
  });

  it("matches the start of a word, not the middle", () => {
    expect(find("agent")).toEqual([1]); // agents
    expect(find("ai")).toEqual([2]); // the word AI; "said" alone must not count
    expect(searchStories([story({ summary: "They said so." })], ["ai"])).toEqual([]);
  });

  it("returns nothing for no match, and for a query with no words in it", () => {
    expect(find("quantum")).toEqual([]);
    expect(find("   ")).toEqual([]);
    expect(find('"')).toEqual([]);
  });

  it("treats regex characters as plain text", () => {
    const cpp = story({ headline: "A C++ (fast) runtime" });
    expect(searchStories([cpp], searchTerms("c++"))).toEqual([cpp]);
    expect(find("d.*k")).toEqual([]);
    expect(find("(")).toEqual([]);
  });

  it("ignores quotes around a phrase", () => {
    expect(find('"eu ai act"')).toEqual([2]);
  });

  it("keeps the order it was given (the file is newest first)", () => {
    const [newer, older] = [story({ id: 9 }, "2026-12-31"), story({ id: 3 }, "2026-12-30")];
    expect(searchStories([newer, older], ["headline"])).toEqual([newer, older]);
  });
});

describe("splitMatches", () => {
  it("marks the matches and loses no text", () => {
    expect(splitMatches("EU AI Act", ["ai"])).toEqual([
      { text: "EU ", match: false },
      { text: "AI", match: true },
      { text: " Act", match: false },
    ]);
  });

  it("returns <script> as plain text, never as markup", () => {
    const headline = "<script>alert(1)</script> news";
    const parts = splitMatches(headline, ["script"]);
    expect(parts.map((p) => p.text).join("")).toBe(headline);
    expect(parts.filter((p) => p.match).map((p) => p.text)).toEqual(["script", "script"]);
  });

  it("returns the text unmarked when there are no terms", () => {
    expect(splitMatches("EU AI Act", [])).toEqual([{ text: "EU AI Act", match: false }]);
  });
});
