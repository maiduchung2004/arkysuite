package io.github.maiduchung2004.arkysuite.core.bot

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ForegroundTrackerTest {
    private val own = "io.github.maiduchung2004.arkysuite"
    private val debugGame = "io.github.maiduchung2004.arkysuite.debuggame"

    @Test fun windowClassificationIgnoresTransientAndNonBlockingOverlays() {
        assertTrue(ForegroundTracker.shouldTrackWindow(true, "com.stove.epic7.AppActivity"))
        assertTrue(ForegroundTracker.shouldTrackWindow(false, "android.app.AlertDialog"))
        assertFalse(ForegroundTracker.shouldTrackWindow(false, "com.miui.gameturbo.HandleView"))
        assertFalse(ForegroundTracker.shouldTrackWindow(false, null))
        assertFalse(ForegroundTracker.shouldTrackWindow(true, "com.android.systemui.VolumePanelDialog"))
        assertFalse(ForegroundTracker.shouldTrackWindow(true, "com.android.systemui.VolumeDialog"))
        assertFalse(ForegroundTracker.shouldTrackWindow(true, "com.android.systemui.media.AlertDialogWithDelegate"))
    }

    @Test fun ownScreensAndDebugActivityHandledCorrectly() {
        val t = ForegroundTracker()
        val panel = t.onWindowEvent(own, "android.widget.FrameLayout", false, own, false, debugGame, "00:00:01")
        assertFalse(panel.tracked)
        assertNull(t.topPackage)

        val act = t.onWindowEvent(own, "$own.MainActivity", true, own, false, debugGame, "00:00:02")
        assertTrue(act.tracked)
        assertEquals(own, t.topPackage)

        val dbgOff = t.onWindowEvent(own, "$own.DebugShopActivity", true, own, false, debugGame, "00:00:03")
        assertTrue(dbgOff.tracked)
        assertEquals(own, dbgOff.trackedPackage)

        val dbgOn = t.onWindowEvent(own, "$own.DebugShopActivity", true, own, true, debugGame, "00:00:04")
        assertTrue(dbgOn.tracked)
        assertEquals(debugGame, dbgOn.trackedPackage)
    }

    @Test fun staleTokenAndConfirmGameFollowHomeAndOwnScreenRules() {
        val t = ForegroundTracker()
        t.setHomePackages(setOf("com.android.launcher"))

        t.onWindowEvent("com.example.other", "OtherActivity", true, own, false, debugGame, "00:00:01")
        assertNull(t.staleToken(serviceConnected = true, ownPackage = own))

        t.onWindowEvent("com.android.launcher", "Launcher", true, own, false, debugGame, "00:00:02")
        val homeToken = t.staleToken(serviceConnected = true, ownPackage = own)
        assertNotNull(homeToken)
        assertNull(t.staleToken(serviceConnected = false, ownPackage = own))

        t.onWindowEvent("com.miui.gameturbo", "OverlayView", false, own, false, debugGame, "00:00:03")
        assertEquals(homeToken, t.staleToken(serviceConnected = true, ownPackage = own))

        assertTrue(t.confirmGame(homeToken!!, serviceConnected = true, clockLabel = "00:00:04"))
        assertTrue(t.gameConfirmed(serviceConnected = true))
        assertFalse(t.gameConfirmed(serviceConnected = false))

        t.onWindowEvent(own, "$own.MainActivity", true, own, false, debugGame, "00:00:05")
        assertFalse(t.gameConfirmed(serviceConnected = true))
        assertFalse(t.confirmGame(homeToken, serviceConnected = true, clockLabel = "00:00:06"))

        t.reset()
        assertNull(t.topPackage)
        assertNull(t.topClass)
        assertNull(t.staleToken(serviceConnected = true, ownPackage = own))
    }

    @Test fun recentEventsKeepsAtMostEightEntries() {
        val t = ForegroundTracker(maxRecent = 8)
        for (i in 1..10) {
            t.onWindowEvent("pkg.$i", "Act$i", true, own, false, debugGame, "00:00:$i")
        }
        val ev = t.recentEvents()
        assertEquals(8, ev.size)
        assertTrue(ev.first().contains("pkg.3"))
        assertTrue(ev.last().contains("pkg.10"))
    }
}
