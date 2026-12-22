package com.samir.ai.assistant;

import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.PixelFormat;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.util.Base64;
import android.util.DisplayMetrics;
import android.view.WindowManager;
import androidx.core.app.NotificationCompat;
import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;

public class ScreenCaptureService extends Service {
    public static final String ACTION_START = "com.samir.ai.assistant.ACTION_START_CAPTURE";
    public static final String ACTION_STOP = "com.samir.ai.assistant.ACTION_STOP_CAPTURE";
    public static final String EXTRA_RESULT_CODE = "result_code";
    public static final String EXTRA_DATA = "data_intent";

    private static final String CHANNEL_ID = "samir_screen_share";
    private static final int NOTIF_ID = 4401;

    private static volatile String latestFrameBase64 = null;
    private static volatile boolean running = false;

    private MediaProjection mediaProjection;
    private VirtualDisplay virtualDisplay;
    private ImageReader imageReader;
    private HandlerThread workerThread;
    private Handler workerHandler;

    public static String getLatestFrameBase64() {
        return latestFrameBase64;
    }

    public static boolean isRunning() {
        return running;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || ACTION_STOP.equals(intent.getAction())) {
            stopProjection();
            stopSelf();
            return START_NOT_STICKY;
        }

        if (ACTION_START.equals(intent.getAction())) {
            startForegroundNotif();
            int resultCode = intent.getIntExtra(EXTRA_RESULT_CODE, Activity.RESULT_CANCELED);
            Intent data = Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                ? intent.getParcelableExtra(EXTRA_DATA, Intent.class)
                : intent.getParcelableExtra(EXTRA_DATA);

            if (resultCode == Activity.RESULT_OK && data != null) {
                startProjection(resultCode, data);
            } else {
                stopSelf();
            }
        }
        return START_NOT_STICKY;
    }

    private void startForegroundNotif() {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && nm != null) {
            NotificationChannel ch = new NotificationChannel(
                CHANNEL_ID,
                "مشاركة شاشة الهاتف مع سمير",
                NotificationManager.IMPORTANCE_LOW
            );
            nm.createNotificationChannel(ch);
        }

        Notification notif = new NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("سمير يرى شاشتك الآن")
            .setContentText("مشاركة شاشة الهاتف نشطة")
            .setSmallIcon(android.R.drawable.ic_menu_view)
            .setOngoing(true)
            .build();

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
        } else {
            startForeground(NOTIF_ID, notif);
        }
    }

    private void startProjection(int resultCode, Intent data) {
        stopProjection();

        MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(Context.MEDIA_PROJECTION_SERVICE);
        if (mpm == null) return;

        mediaProjection = mpm.getMediaProjection(resultCode, data);
        if (mediaProjection == null) return;

        workerThread = new HandlerThread("SamirScreenCapture");
        workerThread.start();
        workerHandler = new Handler(workerThread.getLooper());

        mediaProjection.registerCallback(new MediaProjection.Callback() {
            @Override
            public void onStop() {
                stopProjection();
                stopSelf();
            }
        }, workerHandler);

        DisplayMetrics metrics = new DisplayMetrics();
        WindowManager wm = (WindowManager) getSystemService(Context.WINDOW_SERVICE);
        if (wm != null && wm.getDefaultDisplay() != null) {
            wm.getDefaultDisplay().getRealMetrics(metrics);
        } else {
            metrics = getResources().getDisplayMetrics();
        }

        int srcW = Math.max(360, metrics.widthPixels);
        int srcH = Math.max(640, metrics.heightPixels);
        int targetW = 720;
        int targetH = Math.round((float) srcH * targetW / srcW);
        int density = metrics.densityDpi > 0 ? metrics.densityDpi : DisplayMetrics.DENSITY_DEFAULT;

        imageReader = ImageReader.newInstance(targetW, targetH, PixelFormat.RGBA_8888, 2);
        imageReader.setOnImageAvailableListener(reader -> {
            Image img = null;
            try {
                img = reader.acquireLatestImage();
                if (img == null) return;
                Image.Plane[] planes = img.getPlanes();
                if (planes == null || planes.length == 0) return;

                ByteBuffer buffer = planes[0].getBuffer();
                int pixelStride = planes[0].getPixelStride();
                int rowStride = planes[0].getRowStride();
                int rowPadding = rowStride - pixelStride * targetW;

                Bitmap rawBmp = Bitmap.createBitmap(
                    targetW + rowPadding / pixelStride,
                    targetH,
                    Bitmap.Config.ARGB_8888
                );
                rawBmp.copyPixelsFromBuffer(buffer);
                Bitmap cropped = Bitmap.createBitmap(rawBmp, 0, 0, targetW, targetH);
                rawBmp.recycle();

                ByteArrayOutputStream baos = new ByteArrayOutputStream();
                cropped.compress(Bitmap.CompressFormat.JPEG, 72, baos);
                cropped.recycle();

                latestFrameBase64 = Base64.encodeToString(baos.toByteArray(), Base64.NO_WRAP);
            } catch (Throwable ignored) {
            } finally {
                if (img != null) {
                    try { img.close(); } catch (Throwable ignored) {}
                }
            }
        }, workerHandler);

        virtualDisplay = mediaProjection.createVirtualDisplay(
            "SamirPhoneScreen",
            targetW,
            targetH,
            density,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            imageReader.getSurface(),
            null,
            workerHandler
        );
        running = true;
    }

    private void stopProjection() {
        running = false;
        latestFrameBase64 = null;
        if (virtualDisplay != null) {
            try { virtualDisplay.release(); } catch (Throwable ignored) {}
            virtualDisplay = null;
        }
        if (imageReader != null) {
            try { imageReader.close(); } catch (Throwable ignored) {}
            imageReader = null;
        }
        if (mediaProjection != null) {
            try { mediaProjection.stop(); } catch (Throwable ignored) {}
            mediaProjection = null;
        }
        if (workerThread != null) {
            try { workerThread.quitSafely(); } catch (Throwable ignored) {}
            workerThread = null;
            workerHandler = null;
        }
    }

    @Override
    public void onDestroy() {
        stopProjection();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
