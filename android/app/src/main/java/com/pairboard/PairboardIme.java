package com.pairboard;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.inputmethodservice.InputMethodService;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputConnection;
import android.view.inputmethod.InputMethodManager;
import android.widget.ImageButton;
import android.widget.LinearLayout;
import android.widget.TextView;

public class PairboardIme extends InputMethodService {
    private final Handler main = new Handler(Looper.getMainLooper());

    @Override public void onCreate() {
        super.onCreate();
        Hub.ime = this;
        Hub.ensure(this);
    }

    @Override public void onDestroy() {
        if (Hub.ime == this) Hub.ime = null;
        Hub.release();
        super.onDestroy();
    }

    static String secret(Context c) {
        SharedPreferences p = c.getSharedPreferences("pairboard", MODE_PRIVATE);
        synchronized (PairboardIme.class) {
            String s = p.getString("secret", null);
            if (s == null) { s = Proto.newSecret(); p.edit().putString("secret", s).apply(); }
            return s;
        }
    }

    private View dot;
    private TextView title, sub;

    @Override public View onCreateInputView() {
        float d = getResources().getDisplayMetrics().density;
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.bar));
        View line = new View(this);
        line.setBackgroundColor(getColor(R.color.line));
        root.addView(line, new LinearLayout.LayoutParams(-1, Math.max(1, (int) d)));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding((int) (20 * d), 0, (int) (8 * d), 0);
        root.addView(bar, new LinearLayout.LayoutParams(-1, (int) (60 * d)));

        dot = new View(this);
        LinearLayout.LayoutParams dp = new LinearLayout.LayoutParams((int) (10 * d), (int) (10 * d));
        dp.rightMargin = (int) (14 * d);
        bar.addView(dot, dp);

        LinearLayout texts = new LinearLayout(this);
        texts.setOrientation(LinearLayout.VERTICAL);
        title = new TextView(this);
        title.setTextColor(getColor(R.color.text));
        title.setTextSize(15);
        title.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        title.setSingleLine(true);
        sub = new TextView(this);
        sub.setTextColor(getColor(R.color.text_muted));
        sub.setTextSize(12.5f);
        sub.setSingleLine(true);
        sub.setEllipsize(TextUtils.TruncateAt.END);
        texts.addView(title);
        texts.addView(sub);
        bar.addView(texts, new LinearLayout.LayoutParams(0, -2, 1f));

        ImageButton sw = new ImageButton(this);
        sw.setImageResource(R.drawable.ic_swap);
        sw.setImageTintList(ColorStateList.valueOf(getColor(R.color.text_muted)));
        sw.setBackgroundResource(R.drawable.btn_text);
        sw.setContentDescription("Change keyboard");
        sw.setOnClickListener(v -> ((InputMethodManager) getSystemService(INPUT_METHOD_SERVICE)).showInputMethodPicker());
        bar.addView(sw, new LinearLayout.LayoutParams((int) (48 * d), (int) (48 * d)));
        showStatus();
        return root;
    }

    /** Hands typing back to the keyboard the user had before Pairboard, so they never switch by hand. */
    void switchBack() {
        try {
            String cur = android.provider.Settings.Secure.getString(getContentResolver(), android.provider.Settings.Secure.DEFAULT_INPUT_METHOD);
            if (cur == null || !cur.startsWith(getPackageName() + "/")) return;      // already on another keyboard
            if (switchToPreviousInputMethod()) return;
            // Android sometimes has no "previous" on record: fall back to the first real keyboard that is enabled.
            for (android.view.inputmethod.InputMethodInfo i : ((InputMethodManager) getSystemService(INPUT_METHOD_SERVICE)).getEnabledInputMethodList()) {
                if (i.getPackageName().equals(getPackageName())) continue;
                boolean keyboard = i.getSubtypeCount() == 0;
                for (int k = 0; k < i.getSubtypeCount(); k++) keyboard |= "keyboard".equals(i.getSubtypeAt(k).getMode());
                if (keyboard) { switchInputMethod(i.getId()); return; }
            }
        } catch (RuntimeException ignored) {}
    }

    void showStatus() {
        if (title == null) return;
        boolean up = Hub.connected;
        String mode = Hub.mode;
        dot.setBackgroundResource(up ? R.drawable.dot_ok : R.drawable.dot_warn);
        if (!Hub.enabled(this)) {
            dot.setBackgroundResource(R.drawable.dot_off);
            title.setText("Pairboard is off");
            sub.setText("Turn it on in the Pairboard app when you need it");
        } else if (!up) {
            title.setText("Waiting for laptop");
            sub.setText("Start the Pairboard helper on your laptop");
        } else if (mode.equals("pointer")) {
            title.setText("Pointer mode");
            sub.setText("Arrows move, Enter taps, T goes back to typing");
        } else if (mode.equals("phone")) {
            title.setText("Typing from laptop");
            sub.setText("Shift+Tab takes the keys back");
        } else {
            title.setText("Laptop connected");
            sub.setText("Shift+Tab sends your laptop keys here");
        }
    }

    /** True while this keyboard has a text box to type into. */
    boolean inputActive() { return getCurrentInputConnection() != null; }

    void apply(String m) {
        InputConnection ic = getCurrentInputConnection();
        if (ic == null || m.isEmpty()) return;     // no focused field: drop
        String arg = m.substring(1);
        switch (m.charAt(0)) {
            case 'T': ic.commitText(arg, 1); break;
            case 'K': key(ic, arg); break;
            case 'C': ctrl(ic, arg); break;
            default: break;
        }
    }

    private void ctrl(InputConnection ic, String l) {
        switch (l) {
            case "A": ic.performContextMenuAction(android.R.id.selectAll); break;
            case "C": ic.performContextMenuAction(android.R.id.copy); break;
            case "V": ic.performContextMenuAction(android.R.id.paste); break;
            case "X": ic.performContextMenuAction(android.R.id.cut); break;
            case "Z": ic.performContextMenuAction(android.R.id.undo); break;
            default: break;
        }
    }

    private void key(InputConnection ic, String name) {
        int code;
        switch (name) {
            // Text edits go through the same InputConnection path as commitText so they stay in typing order
            case "BACKSPACE": case "DELETE":
                CharSequence sel = ic.getSelectedText(0);
                if (sel != null && sel.length() > 0) ic.commitText("", 1);
                else if (name.equals("BACKSPACE")) ic.deleteSurroundingTextInCodePoints(1, 0);
                else ic.deleteSurroundingTextInCodePoints(0, 1);
                return;
            case "TAB": code = KeyEvent.KEYCODE_TAB; break;
            case "ESC": code = KeyEvent.KEYCODE_ESCAPE; break;
            case "LEFT": code = KeyEvent.KEYCODE_DPAD_LEFT; break;
            case "RIGHT": code = KeyEvent.KEYCODE_DPAD_RIGHT; break;
            case "UP": code = KeyEvent.KEYCODE_DPAD_UP; break;
            case "DOWN": code = KeyEvent.KEYCODE_DPAD_DOWN; break;
            case "HOME": code = KeyEvent.KEYCODE_MOVE_HOME; break;
            case "END": code = KeyEvent.KEYCODE_MOVE_END; break;
            case "NEWLINE": ic.commitText("\n", 1); return;
            case "ENTER":
                if (Hub.access != null && Hub.access.clickSend()) return;   // chat apps: press their Send button
                EditorInfo ei = getCurrentInputEditorInfo();
                int action = ei == null ? 0 : ei.imeOptions & EditorInfo.IME_MASK_ACTION;
                boolean noAction = ei != null && (ei.imeOptions & EditorInfo.IME_FLAG_NO_ENTER_ACTION) != 0;
                if (!noAction && (action == EditorInfo.IME_ACTION_SEND || action == EditorInfo.IME_ACTION_GO
                        || action == EditorInfo.IME_ACTION_SEARCH)) {
                    ic.performEditorAction(action);
                    return;
                }
                code = KeyEvent.KEYCODE_ENTER; break;
            default: return;
        }
        ic.sendKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN, code));
        ic.sendKeyEvent(new KeyEvent(KeyEvent.ACTION_UP, code));
    }
}
