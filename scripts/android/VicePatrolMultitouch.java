// CI-only Android framework input injector. It must never run on a phone.
// This is not included in the game APK. Coordinates target the disposable
// 1280x720 CI emulator; this is not a physical touchscreen or performance test.
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.InputEvent;
import android.view.MotionEvent;
import java.lang.reflect.Method;

public final class VicePatrolMultitouch {
    private static final int WAIT_FOR_FINISH = 2;
    private static final MotionEvent.PointerProperties[] PROPERTIES = new MotionEvent.PointerProperties[4];
    private static final MotionEvent.PointerCoords[] COORDS = new MotionEvent.PointerCoords[4];
    private static Object manager;
    private static Method inject;
    private static long downTime;

    private static void send(int action, int count) throws Exception {
        MotionEvent event = MotionEvent.obtain(downTime, SystemClock.uptimeMillis(), action, count,
                PROPERTIES, COORDS, 0, 0, 1.0f, 1.0f, 0, 0, InputDevice.SOURCE_TOUCHSCREEN, 0);
        try {
            if (!Boolean.TRUE.equals(inject.invoke(manager, event, WAIT_FOR_FINISH))) {
                throw new IllegalStateException("input injection was rejected");
            }
        } finally {
            event.recycle();
        }
    }

    private static void pause() throws InterruptedException { Thread.sleep(160); }

    public static void main(String[] args) {
        try {
            runGesture();
        } catch (Throwable error) {
            // Publish only a bounded exception type, never logs or coordinates.
            Throwable cause = error.getCause() == null ? error : error.getCause();
            String name = cause.getClass().getSimpleName().replaceAll("[^A-Za-z0-9_]", "_");
            System.out.println("VP_MULTI_TOUCH_FAILURE_" + name.substring(0, Math.min(name.length(), 64)));
        }
    }

    private static void runGesture() throws Exception {
        // In addition to the host-side fixed serial and QEMU check, refuse to
        // execute on a non-emulator even if this class is launched directly.
        Class<?> properties = Class.forName("android.os.SystemProperties");
        String qemu = (String) properties.getMethod("get", String.class).invoke(null, "ro.kernel.qemu");
        if (!"1".equals(qemu)) throw new IllegalStateException("not a QEMU emulator");
        Class<?> inputManager = Class.forName("android.hardware.input.InputManagerGlobal");
        manager = inputManager.getMethod("getInstance").invoke(null);
        inject = inputManager.getMethod("injectInputEvent", InputEvent.class, int.class);
        for (int i = 0; i < 4; i++) {
            PROPERTIES[i] = new MotionEvent.PointerProperties();
            PROPERTIES[i].id = i;
            PROPERTIES[i].toolType = MotionEvent.TOOL_TYPE_FINGER;
            COORDS[i] = new MotionEvent.PointerCoords();
            COORDS[i].pressure = 1.0f;
            COORDS[i].size = 0.05f;
        }
        COORDS[0].x = 160; COORDS[0].y = 560;  // joystick
        COORDS[1].x = 900; COORDS[1].y = 350;  // look
        COORDS[2].x = 1175; COORDS[2].y = 620; // RUN
        downTime = SystemClock.uptimeMillis();
        int active = 0;
        try {
            send(MotionEvent.ACTION_DOWN, 1); active = 1; pause();
            COORDS[0].y = 390;
            send(MotionEvent.ACTION_MOVE, 1); pause();
            send(MotionEvent.ACTION_POINTER_DOWN | (1 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 2); active = 2; pause();
            send(MotionEvent.ACTION_POINTER_DOWN | (2 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 3); active = 3; pause();
            COORDS[1].x = 1020;
            send(MotionEvent.ACTION_MOVE, 3); pause();
            send(MotionEvent.ACTION_POINTER_UP | (2 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 3); active = 2; pause();
            // Look must still work while the joystick remains deflected after RUN releases.
            COORDS[1].x = 970;
            send(MotionEvent.ACTION_MOVE, 2); pause();
            send(MotionEvent.ACTION_POINTER_UP | (1 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 2); active = 1; pause();
            send(MotionEvent.ACTION_UP, 1); active = 0;
            pauseWithHeldTouches();
            System.out.println("VP_MULTI_TOUCH_INJECTION_COMPLETE");
        } finally {
            if (active > 0) {
                try { send(MotionEvent.ACTION_CANCEL, active); } catch (Exception ignored) { }
            }
        }
    }
    private static void pauseWithHeldTouches() throws Exception {
        COORDS[0].x = 160; COORDS[0].y = 560;
        COORDS[1].x = 900; COORDS[1].y = 350;
        COORDS[2].x = 1175; COORDS[2].y = 620;
        COORDS[3].x = 1195; COORDS[3].y = 47; // PAUSE
        downTime = SystemClock.uptimeMillis();
        int active = 0;
        try {
            send(MotionEvent.ACTION_DOWN, 1); active = 1; pause();
            COORDS[0].y = 390;
            send(MotionEvent.ACTION_MOVE, 1); pause();
            send(MotionEvent.ACTION_POINTER_DOWN | (1 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 2); active = 2; pause();
            send(MotionEvent.ACTION_POINTER_DOWN | (2 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 3); active = 3; pause();
            send(MotionEvent.ACTION_POINTER_DOWN | (3 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 4); active = 4; pause();
            send(MotionEvent.ACTION_POINTER_UP | (3 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 4); active = 3;
            Thread.sleep(1000);
            COORDS[3].x = 640; COORDS[3].y = 500; // RESUME
            send(MotionEvent.ACTION_POINTER_DOWN | (3 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 4); active = 4; pause();
            send(MotionEvent.ACTION_POINTER_UP | (3 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 4); active = 3;
            Thread.sleep(1000);
            // Both stale pointers must reach the game but remain unowned.
            COORDS[0].y = 350; COORDS[1].x = 1020;
            send(MotionEvent.ACTION_MOVE, 3); pause();
            send(MotionEvent.ACTION_POINTER_UP | (2 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 3); active = 2; pause();
            send(MotionEvent.ACTION_POINTER_UP | (1 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), 2); active = 1; pause();
            send(MotionEvent.ACTION_UP, 1); active = 0;
        } finally {
            if (active > 0) {
                try { send(MotionEvent.ACTION_CANCEL, active); } catch (Exception ignored) { }
            }
        }
    }

}
