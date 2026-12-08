package com.pairboard;

/** Plain-Java test: run with  javac -d out app/src/main/java/com/pairboard/EditModel.java test/EditModelTest.java && java -cp out com.pairboard.EditModelTest */
public class EditModelTest {
    static int failed = 0;

    static void check(String name, Object got, Object want) {
        if (!got.equals(want)) { failed++; System.out.println("FAIL " + name + ": got [" + got + "] want [" + want + "]"); }
        else System.out.println("PASS " + name);
    }

    static String show(EditModel m) { return m.text + "|" + m.start + "," + m.end; }

    public static void main(String[] a) {
        EditModel m = new EditModel("", 0, 0);
        for (char c : "hello".toCharArray()) m.insert(String.valueOf(c));
        check("fast burst of letters", show(m), "hello|5,5");

        m = new EditModel("", 0, 0);
        m.insert("h"); m.insert("i"); m.backspace(); m.insert("o");
        check("typing and a backspace in one burst", show(m), "ho|2,2");

        m = new EditModel("Hello", -1, -1);
        check("unknown selection puts the caret at the end", show(m), "Hello|5,5");

        m = new EditModel("Hell", 4, 4);
        m.left(); m.insert("-");
        check("caret move then insert in the middle", show(m), "Hel-l|4,4");

        m = new EditModel("ab", 2, 2);
        m.insert("é中😀");
        m.backspace();
        check("backspace removes a whole emoji, not half", show(m), "abé中|4,4");

        m = new EditModel("abc", 0, 3);
        m.insert("x");
        check("typing over a selection replaces it", show(m), "x|1,1");

        m = new EditModel("abc", 0, 0);
        m.selectAll(); m.backspace();
        check("select all then backspace clears", show(m), "|0,0");

        m = new EditModel("abc", 1, 1);
        m.delete();
        check("delete removes the next character", show(m), "ac|1,1");

        m = new EditModel("one\ntwo", 6, 6);
        m.home();
        check("home goes to the start of the line", show(m), "one\ntwo|4,4");
        m.end();
        check("end goes to the end of the line", show(m), "one\ntwo|7,7");
        m.home(); m.left();
        check("left across a line break", show(m), "one\ntwo|3,3");

        m = new EditModel("abc", 3, 3);
        m.right(); m.left(); m.left();
        check("caret stops at the ends", show(m), "abc|1,1");

        m = new EditModel("abc", 3, 3);
        check("moving the caret is not an edit", m.dirty, false);
        m.left();
        check("still not an edit after left", m.dirty, false);
        m.insert("x");
        check("insert marks it for writing", m.dirty, true);

        System.out.println(failed == 0 ? "ALL PASS" : failed + " FAILED");
        System.exit(failed == 0 ? 0 : 1);
    }
}
