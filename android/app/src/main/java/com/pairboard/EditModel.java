package com.pairboard;

/**
 * The text of one text box plus its selection, edited in memory. Typist applies a whole burst of keystrokes here
 * and writes the result to the phone once, so fast typing never depends on reading a field that has not caught up yet.
 * Plain Java: no Android classes, so it is unit-tested on the laptop.
 */
final class EditModel {
    String text;
    int start, end;          // selection; start == end is a caret. Offsets are UTF-16 indexes.
    boolean dirty;           // changed since the last write to the phone

    EditModel(String text, int start, int end) {
        this.text = text;
        this.start = clamp(start, text.length());
        this.end = clamp(end, text.length());
    }

    /** A negative offset means "no selection known": the caret goes to the end. */
    private static int clamp(int v, int len) { return v < 0 ? len : Math.min(v, len); }

    private int lo() { return Math.min(start, end); }
    private int hi() { return Math.max(start, end); }
    private void caret(int p) { start = end = p; }

    void insert(String s) {
        int lo = lo(), hi = hi();
        text = text.substring(0, lo) + s + text.substring(hi);
        caret(lo + s.length());
        dirty = true;
    }

    void backspace() {
        int lo = lo(), hi = hi();
        if (hi > lo) { cut(lo, hi); return; }
        if (lo > 0) cut(text.offsetByCodePoints(lo, -1), lo);
    }

    void delete() {
        int lo = lo(), hi = hi();
        if (hi > lo) { cut(lo, hi); return; }
        if (lo < text.length()) cut(lo, text.offsetByCodePoints(lo, 1));
    }

    private void cut(int from, int to) {
        text = text.substring(0, from) + text.substring(to);
        caret(from);
        dirty = true;
    }

    void left() { caret(hi() > lo() ? lo() : lo() > 0 ? text.offsetByCodePoints(lo(), -1) : 0); }
    void right() { caret(hi() > lo() ? hi() : lo() < text.length() ? text.offsetByCodePoints(lo(), 1) : lo()); }

    void home() {
        int lo = lo();
        caret(lo == 0 ? 0 : text.lastIndexOf('\n', lo - 1) + 1);
    }

    void end() {
        int p = text.indexOf('\n', lo());
        caret(p < 0 ? text.length() : p);
    }

    void selectAll() { start = 0; end = text.length(); }
}
