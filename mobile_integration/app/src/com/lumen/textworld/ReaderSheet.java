package com.lumen.textworld;

import android.app.Activity;
import android.app.Application;
import android.app.Dialog;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.Editable;
import android.text.InputType;
import android.text.TextPaint;
import android.text.TextUtils;
import android.util.TypedValue;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.function.Consumer;

/** Theme-aware, content-sized Android sheet. No project resources or AndroidX required. */
abstract class ReaderSheet {
    final MainActivity a;
    private final Dialog dialog;
    final LinearLayout body;
    private final LinearLayout header, footer;
    final ScrollView scroll;
    final TextView heading, notice;
    final Button primary;
    private final View handle, close;
    private boolean showing;
    private Runnable primaryAction;
    private final TextPaint buttonPaint = new TextPaint(android.graphics.Paint.ANTI_ALIAS_FLAG);

    private final Application.ActivityLifecycleCallbacks lifetime = new Application.ActivityLifecycleCallbacks() {
        @Override public void onActivityDestroyed(Activity activity) {
            if (activity == a) close();
        }
        @Override public void onActivityCreated(Activity activity, Bundle state) {}
        @Override public void onActivityPaused(Activity activity) {}
        @Override public void onActivityStarted(Activity activity) {}
        @Override public void onActivityStopped(Activity activity) {}
        @Override public void onActivityResumed(Activity activity) {}
        @Override public void onActivitySaveInstanceState(Activity activity, Bundle state) {}
    };

    ReaderSheet(MainActivity host, String title) {
        a = host;
        buttonPaint.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP,14,
                a.getResources().getDisplayMetrics()));
        buttonPaint.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        dialog = new Dialog(a) {
            @Override public void onBackPressed() { ReaderSheet.this.back(); }
        };
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dialog.setOwnerActivity(a);
        dialog.setCanceledOnTouchOutside(true);
        dialog.setOnDismissListener(d -> {
            if (!showing) return;
            showing = false;
            a.unregisterActivityLifecycleCallbacks(lifetime);
            dismissed();
        });

        LinearLayout frame = new LinearLayout(a) {
            @Override protected void onMeasure(int widthSpec, int heightSpec) {
                int parent = MeasureSpec.getMode(heightSpec) == MeasureSpec.UNSPECIFIED
                        ? Integer.MAX_VALUE : MeasureSpec.getSize(heightSpec);
                int display = getResources().getDisplayMetrics().heightPixels;
                int limit = Math.min(parent, Math.min(a.dp(740), Math.round(display * .87f)));
                // At smaller heights the keyboard takes priority over the decorative handle.
                boolean compact = limit < a.dp(370);
                if ((handle.getVisibility()==GONE)!=compact) {
                    handle.setVisibility(compact ? GONE : VISIBLE);
                    LinearLayout.LayoutParams caption=(LinearLayout.LayoutParams)notice.getLayoutParams();
                    caption.topMargin=a.dp(compact?4:8);
                    caption.bottomMargin=a.dp(compact?2:4);
                    ((LinearLayout.LayoutParams)primary.getLayoutParams()).topMargin=a.dp(compact?5:10);
                    footer.forceLayout();
                    setPadding(getPaddingLeft(),getPaddingTop(),getPaddingRight(),a.dp(compact?8:12));
                }
                int width = MeasureSpec.getSize(widthSpec);
                int inner = Math.max(0, width - getPaddingLeft() - getPaddingRight());
                int free = MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED);
                int full = MeasureSpec.makeMeasureSpec(inner, MeasureSpec.EXACTLY);
                header.measure(full, free);
                footer.measure(full, free);
                int room = Math.max(0, limit - header.getMeasuredHeight() - footer.getMeasuredHeight()
                        - getPaddingTop() - getPaddingBottom());
                scroll.measure(full, MeasureSpec.makeMeasureSpec(room, MeasureSpec.AT_MOST));
                setMeasuredDimension(width, header.getMeasuredHeight() + footer.getMeasuredHeight()
                        + scroll.getMeasuredHeight() + getPaddingTop() + getPaddingBottom());
            }
        };
        frame.setOrientation(LinearLayout.VERTICAL);
        frame.setPadding(a.dp(20), a.dp(3), a.dp(20), a.dp(12));
        GradientDrawable background = a.bg(a.BG, 0);
        float corner = a.dp(18);
        background.setCornerRadii(new float[]{corner,corner,corner,corner,0,0,0,0});
        frame.setBackground(background);
        frame.setFocusableInTouchMode(true);
        frame.setAccessibilityPaneTitle(title);
        header = a.col();
        LinearLayout grip = a.col();
        grip.setGravity(Gravity.CENTER);
        View stroke = new View(a);
        stroke.setBackground(a.bg(a.CONTROL_EDGE, 2));
        grip.addView(stroke, a.dp(34), a.dp(3));
        handle = grip;
        grip.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        grip.setOnTouchListener(new View.OnTouchListener() {
            float y;
            @Override public boolean onTouch(View v, MotionEvent event) {
                if (event.getActionMasked() == MotionEvent.ACTION_DOWN) y = event.getRawY();
                if (event.getActionMasked() == MotionEvent.ACTION_UP && event.getRawY() - y > a.dp(38)) back();
                return true;
            }
        });
        header.addView(grip, -1, a.dp(20));
        LinearLayout titleBar = a.row();
        heading = a.label(title, 20, a.TEXT);
        heading.setAccessibilityHeading(true);
        a.flex(titleBar, heading);
        close = a.icon("close", "关闭" + title, a.MUTED, this::back);
        close.setOnClickListener(v -> back());
        titleBar.addView(close, a.dp(48), a.dp(48));
        header.addView(titleBar, -1, -2);
        frame.addView(header, -1, -2);

        body = a.col();
        scroll = new ScrollView(a);
        scroll.setFillViewport(false);
        scroll.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS);
        scroll.setVerticalScrollBarEnabled(true);
        scroll.setScrollBarSize(Math.max(1,a.dp(2)));
        scroll.addView(body, new ScrollView.LayoutParams(-1,-2));
        frame.addView(scroll,-1,-2);

        footer = a.col();
        // A subtle boundary only when more options remain below the fixed action.
        View edge=new View(a);
        edge.setBackgroundColor(a.EDGE);
        edge.setAlpha(0);
        footer.addView(edge,-1,Math.max(1,a.dp(.65f)));
        Runnable boundary=()->edge.setAlpha(scroll.canScrollVertically(1)?1f:0f);
        scroll.setOnScrollChangeListener((v,x,y,oldX,oldY)->boundary.run());
        body.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob)->boundary.run());
        scroll.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob)->{
            boundary.run();
            if (b-t!=ob-ot || r-l!=or-ol) followEditor();
        });
        notice = a.text("", 13, a.MUTED);
        notice.setVisibility(View.GONE);
        notice.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        a.margin(footer, notice, 8, 4);
        primary = a.primary("", () -> {});
        primary.setOnClickListener(v -> {
            if (visible() && primary.isEnabled() && primaryAction!=null) primaryAction.run();
        });
        primary.setBackground(a.ripple(a.ACCENT, 11));
        a.margin(footer, primary, 10, 0);
        frame.addView(footer, -1, -2);
        dialog.setContentView(frame, new ViewGroup.LayoutParams(-1,-2));
        frame.requestFocus();
    }

    final void open() {
        if (a.isFinishing() || a.isDestroyed() || showing) return;
        a.hideKeyboard();
        Window w = dialog.getWindow();
        if (w == null) return;
        w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        w.setGravity(Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
        w.setDimAmount(a.palette.lightTheme ? .28f : .46f);
        w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE
                | WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN);
        w.setLayout(sheetWidth(), -2);
        dialog.show();
        showing = true;
        a.registerActivityLifecycleCallbacks(lifetime);
    }
    private int sheetWidth() {
        int host=a.root!=null && a.root.getWidth()>0
                ? a.root.getWidth() : a.getResources().getDisplayMetrics().widthPixels;
        return Math.min(a.dp(600),host);
    }

    final int innerWidth() { return Math.max(1,sheetWidth()-2*a.dp(20)); }
    final int choiceWidth(String[] titles,int count,boolean segmented) {
        int cell=a.dp(48);
        for (String label:titles)
            cell=Math.max(cell,(int)Math.ceil(buttonPaint.measureText(label))+a.dp(10));
        return count*cell+(count-1)*a.dp(segmented?2:5);
    }

    final void close() { if (dialog.isShowing()) dialog.dismiss(); }
    final boolean visible() {
        return showing && dialog.isShowing() && !a.isFinishing() && !a.isDestroyed();
    }
    void back() { close(); }
    void dismissed() {}
    final void lock(boolean busy) {
        dialog.setCancelable(!busy);
        dialog.setCanceledOnTouchOutside(!busy);
        close.setVisibility(busy ? View.INVISIBLE : View.VISIBLE);
    }
    final void feedback(String text, boolean error) {
        int ink=error ? a.WARNING : a.MUTED;
        if (notice.getCurrentTextColor()!=ink) notice.setTextColor(ink);
        if (!TextUtils.equals(notice.getText(),text)) notice.setText(text);
        notice.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
    }
    final void action(String title, Runnable click) {
        primaryAction=click;
        if (primary.isEnabled()!=(click!=null)) primary.setEnabled(click!=null);
        if (!TextUtils.equals(primary.getText(),title)) primary.setText(title);
    }
    final Button quiet(String label, Runnable click) {
        Button b = a.btn(label, click);
        b.setTextSize(14);
        b.setTextColor(a.ACCENT);
        b.setBackground(a.ripple(Color.TRANSPARENT, 8));
        a.pad(b, 6, 6);
        return b;
    }
    // The IME can resize the window after focus has already moved to the custom field.
    // Keep complete lines and the caret inside the scroll viewport, above the fixed action.
    private final Runnable alignEditor=this::alignEditor;
    private void followEditor() {
        if (!(scroll.findFocus() instanceof EditText)) return;
        scroll.removeCallbacks(alignEditor);
        scroll.postOnAnimation(alignEditor);
    }
    private void alignEditor() {
        if (!visible()) return;
        View focused=scroll.findFocus();
        if (!(focused instanceof EditText) || !focused.isShown()) return;
        EditText field=(EditText)focused;
        int height=scroll.getHeight()-a.dp(5);
        if (field instanceof DraftInput && height>0) ((DraftInput)field).fit(height);
        int usable=height-field.getCompoundPaddingTop()-field.getCompoundPaddingBottom();
        if (usable<=0) return;
        // The CJK fallback font can be taller than the primary font on Android 15.
        int lineHeight=Math.max(1,field.getLineHeight());
        android.text.Layout layout=field.getLayout();
        if (layout!=null && layout.getLineCount()>0) {
            int caret=layout.getLineForOffset(Math.max(0,field.getSelectionEnd()));
            for (int n=Math.max(0,caret-3);n<=caret;n++)
                lineHeight=Math.max(lineHeight,layout.getLineBottom(n)-layout.getLineTop(n));
        }
        int lines=Math.max(1,Math.min(4,usable/lineHeight));
        if (field.getMinLines()!=Math.min(2,lines)) field.setMinLines(Math.min(2,lines));
        if (field.getMaxLines()!=lines) field.setMaxLines(lines);
        int offset=field.getScrollY();
        field.requestRectangleOnScreen(new android.graphics.Rect(0,offset,field.getWidth(),offset+field.getHeight()),true);
    }

    final void keyboard(EditText field, boolean show) {
        InputMethodManager keyboard = a.getSystemService(InputMethodManager.class);
        if (show) {
            if (!field.hasFocus()) {
                field.requestFocus();
                field.setSelection(field.length());
            }
            field.post(() -> {
                if (visible() && field.hasFocus() && field.isShown()) {
                    if (keyboard != null) keyboard.showSoftInput(field, InputMethodManager.SHOW_IMPLICIT);
                    followEditor();
                }
            });
        } else {
            if (keyboard != null) keyboard.hideSoftInputFromWindow(field.getWindowToken(), 0);
            field.clearFocus();
        }
    }
    static String clean(CharSequence input) {
        int start=0,end=input.length();
        while (start<end && whitespace(input.charAt(start))) start++;
        while (end>start && whitespace(input.charAt(end-1))) end--;
        return input.subSequence(start,end).toString();
    }
    private static boolean whitespace(char c) {
        return Character.isWhitespace(c) || Character.isSpaceChar(c);
    }
    /** Long hints can measure taller than maxLines, even with a non-empty EditText. */
    private final class DraftInput extends EditText {
        private int maximum=Integer.MAX_VALUE;
        DraftInput() { super(ReaderSheet.this.a); }
        void fit(int height) {
            if (height!=maximum) {
                maximum=height;
                requestLayout();
            }
        }
        @Override protected void onMeasure(int width,int height) {
            int mode=MeasureSpec.getMode(height);
            if (maximum<Integer.MAX_VALUE && (mode==MeasureSpec.UNSPECIFIED
                    || (mode==MeasureSpec.AT_MOST && MeasureSpec.getSize(height)>maximum))) {
                height=MeasureSpec.makeMeasureSpec(maximum,MeasureSpec.AT_MOST);
            }
            super.onMeasure(width,height);
        }
    }

    final class Editor {
        final LinearLayout area = a.col();
        final EditText input = new DraftInput();
        final TextView counter = a.text("", 12, a.MUTED);
        final int max;
        private String cleaned;
        private int count;
        Editor(String label, String hint, int limit, String initial, Runnable changed) {
            max = limit;
            input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE
                    | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
            input.setHint(hint);
            input.setContentDescription(label);
            input.setTextColor(a.TEXT);
            input.setHintTextColor(a.MUTED);
            input.setTextSize(16);
            input.setLineSpacing(a.dp(4),1f);
            input.setOnFocusChangeListener((view,focused)->{
                if (focused) followEditor();
                else {
                    ((DraftInput)input).fit(Integer.MAX_VALUE);
                    input.setMinLines(2);
                    input.setMaxLines(4);
                }
            });
            input.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob)->{
                if (v.isFocused() && (b-t!=ob-ot || r-l!=or-ol)) followEditor();
            });
            input.setMinLines(2);
            input.setMaxLines(4);
            input.setGravity(Gravity.TOP | Gravity.START);
            input.setSaveEnabled(false);
            input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
            input.setImeOptions(EditorInfo.IME_FLAG_NO_EXTRACT_UI | EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
            input.setBackground(a.bg(a.CARD, 10));
            a.pad(input,13,11);
            a.styleControl(input);
            counter.setGravity(Gravity.END);
            input.setText(initial);
            a.margin(area,input,4,1);
            a.margin(area,counter,2,1);
            recount();
            input.addTextChangedListener(new TextWatcher() {
                @Override public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
                @Override public void onTextChanged(CharSequence s,int start,int before,int count) {}
                @Override public void afterTextChanged(Editable s) { recount(); changed.run(); }
            });
        }
        String value(){ return cleaned; }
        int size(){ return count; }
        boolean valid(){ return count>0 && count<=max && cleaned.indexOf('\0')<0; }
        void recount(){
            cleaned=clean(input.getText());
            count=cleaned.codePointCount(0,cleaned.length());
            counter.setText(count + " / " + max);
            counter.setTextColor(count>max ? a.WARNING : a.MUTED);
        }
    }

    /** A single choice, drawn without a platform spinner or a nested dialog. */
    final class Group {
        final LinearLayout area = a.col();
        final ArrayList<Button> buttons = new ArrayList<>();
        final String[] values;
        String chosen;
        final String label;
        final Consumer<String> listener;
        final boolean segmented;
        private boolean initialized;
        Group(String label, String[] values, String[] titles, String value, int columns, Consumer<String> listener) {
            this(label,values,titles,value,columns,false,listener);
        }
        Group(String label,String[] values,String[] titles,String value,int columns,boolean segmented,
              Consumer<String> listener) {
            this.segmented=segmented;
            this.values = values;
            this.chosen = value;
            this.label = label;
            this.listener = listener;
            int perRow=columns;
            while (perRow>1 && choiceWidth(titles,perRow,segmented)>innerWidth()) perRow--;
            if ((titles.length==4 || titles.length==8) && perRow==3) perRow=2;
            if (titles.length==5 && perRow==4) perRow=3;
            LinearLayout row = null;
            for (int i=0;i<titles.length;i++) {
                if (i%perRow==0) {
                    row=a.row();
                    if (segmented) row.setBackground(a.bg(a.CARD,9));
                    a.margin(area,row,2,2);
                }
                final String key=values[i];
                Button b=a.btn(titles[i],()->select(key,true));
                b.setTextSize(14);a.pad(b,4,7);
                buttons.add(b);
                if (i%perRow!=0) row.addView(a.space(segmented?2:5));
                a.flex(row,b);
            }
            select(value,false);
        }
        void select(String next, boolean notify) {
            chosen=next;
            for (int i=0;i<buttons.size();i++) {
                Button b=buttons.get(i);
                boolean on=values[i].equals(next);
                if (initialized && b.isSelected()==on) continue;
                b.setSelected(on);
                b.setTypeface(on ? android.graphics.Typeface.DEFAULT_BOLD : android.graphics.Typeface.DEFAULT);
                b.setBackground(a.ripple(on ? a.TINT : segmented ? Color.TRANSPARENT : a.CARD,9));
                if (on) {
                    GradientDrawable edge=a.bg(Color.TRANSPARENT,9);
                    edge.setStroke(Math.max(1,a.dp(1)),a.ACCENT);
                    b.setForeground(edge);
                } else b.setForeground(null);
                b.setContentDescription(label+"，"+b.getText()+(on?"，已选":""));
            }
            initialized=true;
            if (notify) listener.accept(next);
        }
    }
}
