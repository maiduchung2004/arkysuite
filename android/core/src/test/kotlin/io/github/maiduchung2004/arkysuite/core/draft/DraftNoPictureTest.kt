package io.github.maiduchung2004.arkysuite.core.draft

import kotlin.test.assertEquals
import kotlin.test.assertTrue
import org.junit.Test

class DraftNoPictureTest {
    private val picturesForReports = listOf("DiagSink", "AndroidDiagSink", "rawSnapshot", "dumpRecent")
    private val gamePictures = listOf("canon", "FrameSource", "grab", "peek")
    private val storageAndNetwork = listOf(
        "java\\.io\\.File", "FileOutputStream", "OutputStream", "RandomAccessFile", "java\\.nio\\.file", "java\\.net", "writeBytes", "ImageIO",
        "HeroPictureStore", "HeroPictureFolder", "HeroPictureTransport",
    )

    @Test fun noPictureGoesToTheDiagnostics() {
        assertEquals(emptyList(), DraftSources.naming(DraftSources.core + DraftSources.app, picturesForReports))
    }

    @Test fun codeThatSeesTheGameCannotSaveOrSend() {
        val seeing = DraftSources.core.filter { DraftSources.naming(listOf(it), gamePictures).isNotEmpty() }
        assertTrue(seeing.map { it.name }.containsAll(listOf("DraftWatch.kt", "DraftVision.kt", "DraftMatcher.kt", "DraftScreens.kt")), "$seeing")
        assertEquals(emptyList(), DraftSources.naming(seeing, storageAndNetwork))
    }

    @Test fun savingWouldBeFound() {
        val saving = DraftSources.core.filter { DraftSources.naming(listOf(it), storageAndNetwork).isNotEmpty() }.map { it.name }
        assertTrue(saving.containsAll(listOf("DraftTemplates.kt", "HeroPictureFolder.kt", "HeroPictureTransport.kt")), "$saving")
    }
}
