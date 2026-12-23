package io.github.maiduchung2004.arkysuite.core.feedback

import java.net.URI
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class ReportStatusPageTest {
    private val page = "https://arkysuite-feedback.maiduchung2004.workers.dev/status"

    @Test
    fun menuOpensThePageWithoutAReference() {
        assertEquals(page, ReportStatusPage.url())
    }

    @Test
    fun referenceStaysBehindTheHashSoServersNeverSeeIt() {
        val url = URI(ReportStatusPage.url("K7P2-9QXD"))
        assertEquals("$page#K7P2-9QXD", url.toString())
        assertEquals("K7P2-9QXD", url.fragment)
        assertEquals("/status", url.path)
        assertNull(url.query)
    }

    @Test
    fun anythingElseThanAReferenceIsLeftOut() {
        for (bad in listOf("", "K7P2", "k7p2-9qxd", "K7P2-9QXD\n", "K7P2-9QXD/../x", "IOUL-0000", "K7P2-9QXD?x=1")) {
            assertEquals(page, ReportStatusPage.url(bad), bad)
        }
    }
}
