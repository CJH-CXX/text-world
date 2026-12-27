package com.lumen.textworld;

import android.graphics.*;
import android.graphics.drawable.Drawable;
import java.util.Random;

/** A small night panorama, drawn at the current screen density. */
final class Landscape extends Drawable {
    private final int scene;
    private final boolean overlay;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private static final int[][] COLORS={
        {0xff162f35,0xff71b9a2,0xffffe9bb,0xff396766,0xff21474b,0xff132d32},
        {0xff332b40,0xffde8c64,0xffffd6a1,0xff784852,0xff503245,0xff332339},
        {0xff302542,0xffa379a1,0xffffc7ad,0xff67517d,0xff47395e,0xff27213a},
        {0xff14294a,0xff5399ba,0xffcff0ff,0xff3a6190,0xff24466a,0xff122b4b}
    };
    Landscape(int i,boolean cover){scene=i;overlay=cover;}
    @Override public void setAlpha(int alpha){p.setAlpha(alpha);}
    @Override public void setColorFilter(ColorFilter f){p.setColorFilter(f);}
    @Override public int getOpacity(){return PixelFormat.TRANSLUCENT;}
    @Override public void draw(Canvas c){
        Rect r=getBounds();
        c.save();c.translate(r.left,r.top);c.scale(r.width()/360f,r.height()/150f);
        Path clip=new Path();clip.addRoundRect(new RectF(0,0,360,150),18,18,Path.Direction.CW);
        c.clipPath(clip);
        int[] palette=COLORS[scene];
        p.setShader(new LinearGradient(0,0,0,115,palette[0],palette[1],Shader.TileMode.CLAMP));
        c.drawPaint(p);p.setShader(null);
        Random seed=new Random(107+scene);
        for(int k=0;k<66;k++){
            p.setColor(0x88ffffff);
            c.drawCircle(seed.nextFloat()*360,seed.nextFloat()*74,.2f+seed.nextFloat()*.8f,p);
        }
        float x=overlay?276:203,y=overlay?41:47;
        p.setColor(0x10ffffff);
        c.drawCircle(x,y,49,p);c.drawCircle(x,y,35,p);
        p.setColor(palette[2]);c.drawCircle(x,y,23,p);
        if(scene==3){
            p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(1.6f);c.save();c.rotate(-23,x,y);
            c.drawOval(x-42,y-6,x+42,y+6,p);c.restore();p.setStyle(Paint.Style.FILL);
        }
        for(int band=0;band<3;band++){
            int color=palette[band+3];
            if(scene!=2){
                Path mountain=new Path();mountain.moveTo(0,152);
                float bottom=69+band*24;
                for(int k=0;k<100;k++){
                    double phase=k*.148+band*1.94+scene;
                    float alt=bottom+(float)(Math.sin(phase)*12+Math.sin(phase*2.78)*3
                            +Math.sin(phase*.45)*8+seed.nextFloat()*3);
                    mountain.lineTo(k*3.7f,alt);
                }
                mountain.lineTo(360,155);mountain.close();p.setColor(color);c.drawPath(mountain,p);
            }else{
                for(int left=0;left<360;){
                    int w=10+seed.nextInt(17),top=48+band*25+seed.nextInt(30);
                    p.setColor(color);c.drawRect(left,top,left+w,150,p);
                    p.setColor(0xbbffce9c);
                    for(int m=left+3;m<left+w-2;m+=5)for(int n=top+4;n<140;n+=7)
                        if(seed.nextInt(5)==0)c.drawRect(m,n,m+2,n+3,p);
                    left+=w;
                }
            }
        }
        if(scene<2){
            p.setColor(palette[5]);
            float cx=overlay?226:115;
            c.drawRect(cx-7,76,cx+7,138,p);
            for(int k=0;k<3;k++){
                float yy=74+k*10,w=11+2*k;
                Path roof=new Path();roof.moveTo(cx,yy-8);roof.quadTo(cx+w*.5f,yy,cx+w,yy-1);
                roof.lineTo(cx+w-3,yy+2);roof.lineTo(cx-w+3,yy+2);roof.lineTo(cx-w,yy-1);
                roof.quadTo(cx-w*.5f,yy,cx,yy-8);c.drawPath(roof,p);
                p.setColor(palette[2]);c.drawRect(cx-1,yy+3,cx+1,yy+6,p);p.setColor(palette[5]);
            }
            c.drawRect(cx-.7f,60,cx+.7f,70,p);
            for(int k=0;k<4;k++){
                float a=cx+28+seed.nextFloat()*31,b=35+seed.nextFloat()*14;
                p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(1);
                Path bird=new Path();bird.moveTo(a-5,b-2);bird.quadTo(a-2,b-3,a,b);
                bird.quadTo(a+2,b-4,a+5,b-4);c.drawPath(bird,p);p.setStyle(Paint.Style.FILL);
            }
        }
        if(overlay){
            p.setShader(new LinearGradient(0,0,280,0,0xdc10181e,0x0910181e,Shader.TileMode.CLAMP));
            c.drawPaint(p);p.setShader(null);
        }
        c.restore();
    }
}
