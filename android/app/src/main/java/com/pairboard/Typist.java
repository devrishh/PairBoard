package com.pairboard;

import android.accessibilityservice.AccessibilityService;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.text.Spanned;
import android.util.Log;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction;

import java.util.ArrayList;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Types into whatever text box is on screen through the accessibility service, so the phone's own keyboard
 * (Gboard, Samsung Keyboard...) stays in use and no keyboard has to be switched.
 * Messages are the same as the Pairboard keyboard takes: T<text>, K<key name>, C<letter>.
 *
 * Fast typing: messages queue up and run one burst at a time on their own thread. A burst is applied to an in-memory
 * copy of the text (EditModel) and written to the field once, so nothing depends on reading a field that has not caught
 * up with the last write. Right after a write, the copy is trusted over what the field reports.
 */
final class Typist {
    private static final long TRUST_MS = 500;      // a field read this soon after our own write may be stale: trust our copy

    private final PairboardAccess svc;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final ConcurrentLinkedQueue<String> queue = new ConcurrentLinkedQueue<>();
    private volatile EditModel last;               // what we last wrote, and where
    private volatile String lastKey = "";
    private volatile long lastAt;

    Typist(PairboardAccess svc) { this.svc = svc; }

    void handle(String m) {
        if (m.isEmpty()) return;
        queue.add(m);
        worker.execute(this::drain);
    }

    /** Typing on: put the caret in the screen's text box. */
    void focus() { worker.execute(() -> target(true)); }

    /** The screen changed under us (a tap, a send): forget the copy of the text. */
    void invalidate() { last = null; }

    /** Another app's window changed: forget the copy, unless we wrote a moment ago (that is our own typing settling). */
    void screenChanged() { if (SystemClock.uptimeMillis() - lastAt > TRUST_MS) last = null; }

    private void drain() {
        ArrayList<String> burst = new ArrayList<>();
        for (String m; (m = queue.poll()) != null; ) burst.add(m);
        if (burst.isEmpty()) return;
        try { run(burst); } catch (RuntimeException e) { Log.w("Pairboard", "typing failed: " + e); last = null; }
    }

    private void run(ArrayList<String> burst) {
        AccessibilityNodeInfo n = null;
        EditModel model = null;
        for (String m : burst) {
            char c = m.charAt(0);
            String arg = m.substring(1);
            if (c == 'K' && arg.equals("ESC")) {
                commit(n, model); model = null; n = null; last = null;
                svc.performGlobalAction(AccessibilityService.GLOBAL_ACTION_BACK);
                continue;
            }
            if (model == null) {
                n = target(true);
                if (n == null) continue;                          // no text box on this screen: drop
                model = load(n);
            }
            switch (c) {
                case 'T': model.insert(arg); break;
                case 'K':
                    if (!key(n, model, arg)) { model = null; n = null; }
                    break;
                case 'C':
                    if (!ctrl(n, model, arg)) { model = null; n = null; }
                    break;
                default: break;
            }
        }
        commit(n, model);
    }

    // ---- reading and writing the field

    /** The focused text box, or the first visible one (given focus and a click so the caret shows). Null when the screen has none. */
    AccessibilityNodeInfo target(boolean activate) {
        AccessibilityNodeInfo root = svc.getRootInActiveWindow();
        if (root == null) return null;
        AccessibilityNodeInfo f = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (f != null && f.isEditable()) return f;
        AccessibilityNodeInfo e = firstEditable(root, new int[]{0});
        if (e != null && activate) {
            e.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
            e.performAction(AccessibilityNodeInfo.ACTION_CLICK);
            SystemClock.sleep(350);          // the app reshuffles the field as it takes focus: let it settle before typing
            AccessibilityNodeInfo r2 = svc.getRootInActiveWindow();
            AccessibilityNodeInfo again = r2 == null ? null : r2.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            if (again != null && again.isEditable()) return again;
            e.refresh();
        }
        return e;
    }

    private static AccessibilityNodeInfo firstEditable(AccessibilityNodeInfo n, int[] budget) {
        if (n == null || budget[0]++ > 3000) return null;
        if (n.isEditable() && n.isEnabled() && n.isVisibleToUser()) return n;
        for (int i = 0; i < n.getChildCount(); i++) {
            AccessibilityNodeInfo r = firstEditable(n.getChild(i), budget);
            if (r != null) return r;
        }
        return null;
    }

    private static String key(AccessibilityNodeInfo n) {
        String id = n.getViewIdResourceName();
        return n.getPackageName() + "/" + (id != null ? id : n.getClassName());
    }

    /** The text the user typed. Placeholders ("Message", "Search"...) are not text, however the app exposes them. */
    private static String realText(AccessibilityNodeInfo n) {
        CharSequence t = n.getText();
        if (t == null || n.isShowingHintText()) return "";
        String text = t.toString();
        CharSequence hint = n.getHintText();
        if (hint != null && hint.length() > 0) {
            String h = hint.toString();
            if (text.equals(h)) return "";                                      // placeholder exposed as the text
            if (text.endsWith(", " + h)) return text.substring(0, text.length() - h.length() - 2);   // Material fields: "typed, hint"
        }
        return text;
    }

    /**
     * What the field holds now. Our own copy of the text wins when the field's report is just our last write read back:
     * still catching up (within TRUST_MS), identical, or the same text with a placeholder tacked on (", Name", which
     * Material text boxes report). Anything else means the field changed behind our back (a message was sent, the user
     * edited on the phone), so the field is believed.
     */
    private EditModel load(AccessibilityNodeInfo n) {
        CharSequence raw = n.getText();
        String shown = raw == null || n.isShowingHintText() ? "" : raw.toString();
        EditModel mine = last;
        if (mine != null && lastKey.equals(key(n))) {
            boolean recent = SystemClock.uptimeMillis() - lastAt < TRUST_MS;
            boolean same = shown.equals(mine.text) || realText(n).equals(mine.text);
            boolean placeholderAdded = !mine.text.isEmpty() && shown.startsWith(mine.text) && shown.startsWith(", ", mine.text.length());
            if (recent || same || placeholderAdded) return new EditModel(mine.text, mine.start, mine.end);
        }
        return fresh(n);
    }

    /**
     * Reads a field we know nothing about, and works out how much of the text it reports is really typed. Apps expose
     * their placeholder ("Message", "ask Meta AI or Search") as the field's text without saying so, and Material boxes add
     * ", Name" to it. Whatever is reported, the caret can only be placed inside the characters that are really there, so
     * the real length is found by asking the field to put the caret at different places (binary search, a few asks).
     */
    private static EditModel fresh(AccessibilityNodeInfo n) {
        String t = realText(n);
        if (t.isEmpty()) return new EditModel("", 0, 0);
        int a = n.getTextSelectionStart(), b = n.getTextSelectionEnd();
        int lo = 0, hi = t.length();
        while (lo < hi) {
            int mid = (lo + hi + 1) / 2;
            if ((a == 0 && b == mid) || select(n, 0, mid)) lo = mid; else hi = mid - 1;   // a field refuses a selection it already has, so skip that one
        }
        CharSequence raw = n.getText();
        if (lo == 0 && raw instanceof Spanned) return new EditModel(t, a, b);   // typed text is Spanned; if it still never answers, the field takes no selection: believe it
        if (lo < t.length()) Log.d("Pairboard", "field reports [" + t + "] but only " + lo + " characters are real");
        t = t.substring(0, lo);
        if (a < 0 || b < 0 || a > lo || b > lo) { a = b = lo; }
        select(n, a, b);
        return new EditModel(t, a, b);
    }

    /** Writes the burst's result to the field in one go. */
    private void commit(AccessibilityNodeInfo n, EditModel m) {
        if (n == null || m == null) return;
        if (m.dirty) {
            if (!setText(n, m.text)) {                                          // the app replaced its field: find it again
                AccessibilityNodeInfo again = target(false);
                if (again == null || !setText(again, m.text)) { last = null; return; }
                n = again;
            }
            m.dirty = false;
        }
        select(n, m.start, m.end);
        last = new EditModel(m.text, m.start, m.end);
        lastKey = key(n);
        lastAt = SystemClock.uptimeMillis();
    }

    private static boolean setText(AccessibilityNodeInfo n, String text) {
        Bundle b = new Bundle();
        b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text);
        return n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b);
    }

    private static boolean select(AccessibilityNodeInfo n, int start, int end) {
        Bundle b = new Bundle();
        b.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_START_INT, start);
        b.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_END_INT, end);
        return n.performAction(AccessibilityNodeInfo.ACTION_SET_SELECTION, b);
    }

    // ---- keys. Each returns false when the field must be looked up again afterwards.

    private boolean key(AccessibilityNodeInfo n, EditModel m, String name) {
        switch (name) {
            case "BACKSPACE": m.backspace(); return true;
            case "DELETE": m.delete(); return true;
            case "LEFT": m.left(); return true;
            case "RIGHT": m.right(); return true;
            case "HOME": m.home(); return true;
            case "END": m.end(); return true;
            case "NEWLINE": if (n.isMultiLine()) { m.insert("\n"); return true; } return enter(n, m);
            case "ENTER": return enter(n, m);
            default: return true;                                 // TAB, UP, DOWN: nothing sensible without a keyboard
        }
    }

    /** Enter: press the chat app's Send button, else the keyboard's action key (API 30+), else a new line in multi-line boxes. */
    private boolean enter(AccessibilityNodeInfo n, EditModel m) {
        boolean wrote = m.dirty;
        commit(n, m);
        if (wrote) SystemClock.sleep(150);                        // chat apps swap in their Send button once there is text
        if (svc.clickSend()) { last = null; return false; }
        if (Build.VERSION.SDK_INT >= 30 && n.performAction(AccessibilityAction.ACTION_IME_ENTER.getId())) { last = null; return false; }
        if (n.isMultiLine()) m.insert("\n");
        return true;
    }

    private boolean ctrl(AccessibilityNodeInfo n, EditModel m, String l) {
        switch (l) {
            case "A": m.selectAll(); return true;
            case "C": commit(n, m); n.performAction(AccessibilityNodeInfo.ACTION_COPY); return true;
            case "X": commit(n, m); n.performAction(AccessibilityNodeInfo.ACTION_CUT); last = null; return false;
            case "V": commit(n, m); n.performAction(AccessibilityNodeInfo.ACTION_PASTE); last = null; return false;
            default: return true;                                 // undo has no accessibility action
        }
    }
}
