package io.github.maiduchung2004.arkysuite.core.feedback

import com.sun.net.httpserver.HttpServer
import java.net.InetSocketAddress
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertTrue

class DonateCoreTest {
    @Test
    fun nicknameCleanupAndLimits() {
        assertEquals("Đại ca E7", FeedbackCore.cleanNickname("  Đại   ca\t\nE7  "))
        assertEquals(40, FeedbackCore.cleanNickname("a".repeat(60)).length)
        assertEquals("me@example.com", FeedbackCore.cleanEmail("  me@example.com\t\n "))
        assertEquals("", FeedbackCore.cleanEmail("   "))
        assertTrue(DonateCore.validAmount(50_000))
        assertTrue(!DonateCore.validAmount(500))
    }

    @Test
    fun qrMatrixValidDimensionsAndFinders() {
        val payload = "00020101021238570010A00000072701270006970422011316901414888880208QRIBFTTA53037045405500005802VN62150811ARKY 7K2P9Q6304B7E1"
        val mat = DonateCore.encodeQrMatrix(payload)
        assertTrue(mat.version in 1..14)
        assertEquals(61, mat.size)
        assertEquals(mat.version * 4 + 17, mat.size)
        assertEquals(mat.size * mat.size, mat.modules.size)
        assertTrue(mat.modules[0])
        assertTrue(mat.modules[6])
        assertTrue(mat.modules[6 * mat.size])
    }

    @Test
    fun createAndPollIntentOverLocalServer() {
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/v1/donate/intent") { ex ->
            when (ex.requestMethod) {
                "POST" -> {
                    val body = """{"code":"7K2P9Q","transfer_note":"ARKY 7K2P9Q","qr_payload":"000201TEST","amount_vnd":50000,"bank":{"bin":"970422","name":"MB Bank","account":"1690141488888","holder":"TEST"},"kofi_url":"","sponsor_url":""}""".toByteArray()
                    ex.sendResponseHeaders(201, body.size.toLong())
                    ex.responseBody.use { it.write(body) }
                }
                "GET" -> {
                    val body = """{"status":"paid","amount_vnd":50000,"nickname":"Tester"}""".toByteArray()
                    ex.sendResponseHeaders(200, body.size.toLong())
                    ex.responseBody.use { it.write(body) }
                }
                else -> ex.sendResponseHeaders(405, -1)
            }
        }
        server.start()
        try {
            val client = DonateClient("http://127.0.0.1:${server.address.port}", "Arkysuite-Test")
            val intent = client.createIntent("Tester", 50_000)
            assertNotNull(intent)
            assertEquals("7K2P9Q", intent.code)
            assertEquals("ARKY 7K2P9Q", intent.transferNote)
            val st = client.pollIntent("7K2P9Q")
            assertNotNull(st)
            assertEquals("paid", st.status)
            assertEquals(50_000, st.amountVnd)
        } finally {
            server.stop(0)
        }
    }
}
