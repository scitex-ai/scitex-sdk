/**
 * PdfViewer fit-width geometry: the page is sized to the container's CONTENT
 * box, never to `clientWidth`. `npx vitest run`
 *
 * THE DEFECT THIS PINS, measured by scitex-writer at 390x844 (chromium, their
 * PR #396 / v2.43.3 — the first app to render this primitive on a phone): with
 * `.pdf-viewer-host { padding: 16px }`, fit-width produced a 382px canvas at
 * x=16, i.e. a right edge of 398 on a 390px viewport and a container
 * scrollWidth of 414 against a clientWidth of 382. Writer removed the phone
 * gutter to work around it; the fix belongs here, where the geometry is
 * computed.
 *
 * jsdom has no layout engine (`clientWidth` is 0 and there is no canvas
 * geometry), so this file tests the ARITHMETIC that was wrong, which is why the
 * helper is a pure function. The end-to-end 390px measurement is recorded on
 * the card from a real browser.
 */

import { describe, expect, it } from "vitest";

import {
  canvasBackingSize,
  contentBoxWidth,
  contentFitScale,
  MAX_CANVAS_PIXELS,
} from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/app/pdf-viewer";

describe("contentBoxWidth — the fit-width input", () => {
  it("subtracts BOTH horizontal paddings from clientWidth", () => {
    // Arrange
    const clientWidth = 390;
    const padding = 16;
    // Act
    const width = contentBoxWidth(clientWidth, padding, padding);
    // Assert
    expect(width).toBe(358);
  });

  it("leaves a padding-free container unchanged", () => {
    // Arrange
    const clientWidth = 390;
    // Act
    const width = contentBoxWidth(clientWidth, 0, 0);
    // Assert
    expect(width).toBe(390);
  });

  it("handles an asymmetric gutter", () => {
    // Arrange
    const clientWidth = 390;
    // Act
    const width = contentBoxWidth(clientWidth, 20, 4);
    // Assert
    expect(width).toBe(366);
  });

  it("never returns a negative width when the padding exceeds the box", () => {
    // Arrange
    const clientWidth = 20;
    // Act
    const width = contentBoxWidth(clientWidth, 16, 16);
    // Assert
    expect(width).toBe(0);
  });

  it("REFUSES TO BE THE PADDING-INCLUSIVE VALUE — the arm that can fail", () => {
    // Arrange — this is the exact arithmetic the defect produced: sizing to
    // clientWidth, which is why the canvas overflowed by 2x padding.
    const clientWidth = 390;
    const paddingInclusive = clientWidth;
    // Act
    const width = contentBoxWidth(clientWidth, 16, 16);
    // Assert
    expect(width).not.toBe(paddingInclusive);
  });

  it("shrinks monotonically as the gutter grows, so the direction cannot invert", () => {
    // Arrange
    const clientWidth = 390;
    // Act
    const narrow = contentBoxWidth(clientWidth, 24, 24);
    const wide = contentBoxWidth(clientWidth, 8, 8);
    // Assert
    expect(narrow < wide).toBe(true);
  });
});

/*
 * Phone legibility (seen on a 390x844 phone, DPR 2, 2026-12-06): the page
 * canvas was backed at its CSS size, so the browser upscaled it and the text
 * was blurry; and a fit-to-width sheet kept its print margins, leaving the text
 * block a third of the screen at an unreadable size.
 */
describe("canvasBackingSize — the page is rendered at the device pixel ratio", () => {
  it("backs a 390px-wide page with 780 pixels on a DPR-2 phone", () => {
    // Arrange / Act
    const backing = canvasBackingSize(390, 552, 2);
    // Assert
    expect(backing).toEqual({ width: 780, height: 1104, ratio: 2 });
  });

  it("keeps one pixel per CSS pixel on a standard screen", () => {
    // Arrange / Act
    const backing = canvasBackingSize(800, 1131, 1);
    // Assert
    expect(backing.ratio).toBe(1);
  });

  it("never allocates more than a mobile browser allows at a large zoom", () => {
    // Arrange / Act
    const backing = canvasBackingSize(3000, 4243, 3);
    // Assert
    expect(backing.width * backing.height <= MAX_CANVAS_PIXELS).toBe(true);
  });

  it("treats a missing or nonsensical ratio as 1", () => {
    // Arrange / Act
    const ratios = [NaN, 0, -2].map((dpr) => canvasBackingSize(100, 100, dpr).ratio);
    // Assert
    expect(ratios).toEqual([1, 1, 1]);
  });
});

describe("contentFitScale — the text block fills a narrow pane", () => {
  it("is larger than the whole-sheet fit when the sheet has margins", () => {
    // Arrange: A4 (595 pt) with ~72 pt margins on a 390px pane.
    const sheetFit = 390 / 595;
    // Act
    const textFit = contentFitScale(390, 72, 523);
    // Assert
    expect(textFit > sheetFit * 1.25).toBe(true);
  });

  it("leaves the gutter on both sides of the text", () => {
    // Arrange / Act
    const scale = contentFitScale(390, 100, 500, 8);
    // Assert
    expect(scale * 400).toBeCloseTo(374);
  });

  it("returns 0 when there is nothing to fit", () => {
    // Arrange / Act
    const scales = [contentFitScale(390, 10, 10), contentFitScale(10, 0, 100, 8)];
    // Assert
    expect(scales).toEqual([0, 0]);
  });
});
