package com.samir.ai.assistant;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.media.projection.MediaProjectionManager;
import androidx.activity.result.ActivityResult;
import androidx.core.content.ContextCompat;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "ScreenShare")
public class ScreenSharePlugin extends Plugin {

    @PluginMethod
    public void startCapture(PluginCall call) {
        if (ScreenCaptureService.isRunning()) {
            JSObject ret = new JSObject();
            ret.put("status", "started");
            call.resolve(ret);
            return;
        }
        MediaProjectionManager mpm = (MediaProjectionManager) getContext().getSystemService(Context.MEDIA_PROJECTION_SERVICE);
        if (mpm == null) {
            call.reject("MediaProjection unavailable");
            return;
        }
        Intent captureIntent = mpm.createScreenCaptureIntent();
        startActivityForResult(call, captureIntent, "handleProjectionResult");
    }

    @ActivityCallback
    private void handleProjectionResult(PluginCall call, ActivityResult result) {
        if (call == null) return;
        if (result.getResultCode() != Activity.RESULT_OK || result.getData() == null) {
            call.reject("canceled");
            return;
        }
        Intent svcIntent = new Intent(getContext(), ScreenCaptureService.class);
        svcIntent.setAction(ScreenCaptureService.ACTION_START);
        svcIntent.putExtra(ScreenCaptureService.EXTRA_RESULT_CODE, result.getResultCode());
        svcIntent.putExtra(ScreenCaptureService.EXTRA_DATA, result.getData());
        ContextCompat.startForegroundService(getContext(), svcIntent);

        JSObject ret = new JSObject();
        ret.put("status", "started");
        call.resolve(ret);
    }

    @PluginMethod
    public void getFrame(PluginCall call) {
        String b64 = ScreenCaptureService.getLatestFrameBase64();
        JSObject ret = new JSObject();
        ret.put("running", ScreenCaptureService.isRunning());
        ret.put("base64", b64 != null ? b64 : "");
        ret.put("mime_type", "image/jpeg");
        call.resolve(ret);
    }

    @PluginMethod
    public void stopCapture(PluginCall call) {
        Intent svcIntent = new Intent(getContext(), ScreenCaptureService.class);
        svcIntent.setAction(ScreenCaptureService.ACTION_STOP);
        getContext().startService(svcIntent);
        JSObject ret = new JSObject();
        ret.put("status", "stopped");
        call.resolve(ret);
    }
}
