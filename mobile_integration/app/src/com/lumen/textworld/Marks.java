package com.lumen.textworld;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.drawable.Drawable;

/** Toolbar and drawer symbols, drawn in a shared 24-unit coordinate system. */
final class Marks extends Drawable {
    private final Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final int size;

    Marks(String mark, int color, int sizePx) {
        size = sizePx;
        pen.setColor(color);
        pen.setStrokeWidth(1.8f);
        pen.setStyle(Paint.Style.STROKE);
        pen.setStrokeJoin(Paint.Join.ROUND);
        pen.setStrokeCap(Paint.Cap.ROUND);
        switch (mark) {
            case "menu":
                line(3, 8, 21, 8);
                line(3, 16, 15, 16);
                break;
            case "back":
                line(20, 12, 4, 12);
                line(11, 5, 4, 12, 11, 19);
                break;
            case "details":
                line(3, 7, 12.5f, 7);
                line(17.5f, 7, 21, 7);
                circle(15, 7, 2.5f);
                line(3, 17, 6.5f, 17);
                line(11.5f, 17, 21, 17);
                circle(9, 17, 2.5f);
                break;
            case "story":
                path.moveTo(7, 4);
                path.lineTo(17, 4);
                path.quadTo(21, 4, 21, 8);
                path.lineTo(21, 14);
                path.quadTo(21, 18, 17, 18);
                path.lineTo(10, 18);
                path.lineTo(4, 21);
                path.lineTo(4.5f, 17);
                path.quadTo(3, 16, 3, 14);
                path.lineTo(3, 8);
                path.quadTo(3, 4, 7, 4);
                path.close();
                line(8, 11, 16, 11);
                break;
            case "system":
                line(2.5f, 7, 12, 2.5f, 21.5f, 7, 12, 11.5f);
                path.close();
                line(2.5f, 12, 12, 16.5f, 21.5f, 12);
                line(2.5f, 17, 12, 21.5f, 21.5f, 17);
                break;
            case "spark":
                star(10, 13, 7.5f, 8.5f);
                line(19, 2.5f, 19, 7.5f);
                line(16.5f, 5, 21.5f, 5);
                break;
            case "down":
                line(5.5f, 9, 12, 15.5f, 18.5f, 9);
                break;
            case "plus":
                line(12, 4, 12, 20);
                line(4, 12, 20, 12);
                break;
            case "send":
                line(12, 20, 12, 4);
                line(5, 11, 12, 4, 19, 11);
                break;
            case "book":
                path.moveTo(12, 6);
                path.quadTo(8, 3, 2.5f, 4.5f);
                path.lineTo(2.5f, 18.5f);
                path.quadTo(8, 17, 12, 20);
                path.quadTo(16, 17, 21.5f, 18.5f);
                path.lineTo(21.5f, 4.5f);
                path.quadTo(16, 3, 12, 6);
                path.close();
                line(12, 6, 12, 20);
                break;
            case "compass":
                circle(12, 12, 9.5f);
                line(16.5f, 7.5f, 13.75f, 13.75f, 7.5f, 16.5f, 10.25f, 10.25f);
                path.close();
                break;
            case "settings":
                for (int i = 0; i < 8; i++) {
                    double angle = Math.PI * i / 4;
                    tooth(angle - .26, 7.8, i == 0);
                    tooth(angle - .15, 10, false);
                    tooth(angle + .15, 10, false);
                    tooth(angle + .26, 7.8, false);
                }
                path.close();
                circle(12, 12, 3.25f);
                break;
            case "close":
                line(5, 5, 19, 19);
                line(5, 19, 19, 5);
                break;
            case "check":
                line(3.5f, 12, 9, 17.5f, 20.5f, 6);
                break;
            case "right":
                line(9, 5.5f, 15.5f, 12, 9, 18.5f);
                break;
            case "history":
                path.addArc(3.5f, 3.5f, 20.5f, 20.5f, 152, -298);
                line(3, 3.5f, 3, 8.5f, 8, 8.5f);
                line(12, 7.5f, 12, 12.5f, 15, 14.5f);
                break;
            case "more":
            default:
                pen.setStyle(Paint.Style.FILL);
                circle(5, 12, 1.6f);
                circle(12, 12, 1.6f);
                circle(19, 12, 1.6f);
        }
    }

    private void tooth(double angle, double radius, boolean first) {
        float x = (float) (12 + Math.cos(angle) * radius);
        float y = (float) (12 + Math.sin(angle) * radius);
        if (first) path.moveTo(x, y);
        else path.lineTo(x, y);
    }

    private void line(float... points) {
        path.moveTo(points[0], points[1]);
        for (int i = 2; i < points.length; i += 2) path.lineTo(points[i], points[i + 1]);
    }

    private void circle(float x, float y, float r) {
        path.addCircle(x, y, r, Path.Direction.CW);
    }

    private void star(float x, float y, float width, float height) {
        float dx = width * .8f, dy = height * .8f;
        path.moveTo(x, y - height);
        path.cubicTo(x + 1, y - dy / 2, x + dx / 2, y - 1, x + width, y);
        path.cubicTo(x + dx / 2, y + 1, x + 1, y + dy / 2, x, y + height);
        path.cubicTo(x - 1, y + dy / 2, x - dx / 2, y + 1, x - width, y);
        path.cubicTo(x - dx / 2, y - 1, x - 1, y - dy / 2, x, y - height);
        path.close();
    }

    @Override public void draw(Canvas canvas) {
        Rect bounds = getBounds();
        float scale = Math.min(bounds.width(), bounds.height()) / 24f;
        int saved = canvas.save();
        canvas.translate(bounds.exactCenterX(), bounds.exactCenterY());
        canvas.scale(scale, scale);
        canvas.translate(-12, -12);
        canvas.drawPath(path, pen);
        canvas.restoreToCount(saved);
    }

    @Override public int getIntrinsicWidth() { return size; }
    @Override public int getIntrinsicHeight() { return size; }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    @Override public int getAlpha() { return pen.getAlpha(); }

    @Override public void setAlpha(int alpha) {
        pen.setAlpha(alpha);
        invalidateSelf();
    }

    @Override public void setColorFilter(ColorFilter filter) {
        pen.setColorFilter(filter);
        invalidateSelf();
    }
}
