package io.github.maiduchung2004.arkysuite.core.draft

import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue
import org.junit.Test

class DraftSettingsTest {
    private val stored = mapOf(
        DraftSettings.MY_GRADE to "champion", DraftSettings.OPP_GRADE to "gold", DraftSettings.RULE to "rta_cs_dodge_down_desc",
        DraftSettings.OWNED to setOf("c1001", "c2001"), "sound_enabled" to true,
    )

    @Test fun readsWhatWasSaved() {
        val expected = MatchContext("champion", "gold", "rta_cs_dodge_down_desc", setOf("c1001", "c2001"))
        assertEquals(expected, DraftSettings.read(stored))
        assertEquals(MatchContext(), DraftSettings.read(emptyMap<String, Any?>()))
    }

    @Test fun damagedValuesReadAsNotSet() {
        for (bad in listOf<Any?>(null, 7, true, "", "bronze", "Legend", setOf("legend"))) {
            val read = DraftSettings.read(stored + mapOf(DraftSettings.MY_GRADE to bad, DraftSettings.OPP_GRADE to bad))
            assertEquals(DraftSettings.read(stored).copy(myGrade = null, oppGrade = null), read, "$bad")
        }
        for (bad in listOf<Any?>(null, 7L, "", "x".repeat(81), setOf("rule"))) {
            assertEquals(null, DraftSettings.read(stored + (DraftSettings.RULE to bad)).rule, "$bad")
        }
        for (bad in listOf<Any?>(null, "c1001", 3, emptySet<String>())) {
            assertEquals(emptySet(), DraftSettings.read(stored + (DraftSettings.OWNED to bad)).owned, "$bad")
        }
        assertEquals(setOf("c1001"), DraftSettings.read(mapOf(DraftSettings.OWNED to setOf("c1001", 7, null, "", "Ras", "c10011"))).owned)
    }

    @Test fun consentHoldsOnlyForTheListItWasGivenFor() {
        val yes = mapOf(DraftSettings.PICTURES_OK to true, DraftSettings.PICTURES_LIST to "abc")
        assertTrue(DraftSettings.picturesAllowed(yes, "abc"))
        assertFalse(DraftSettings.picturesAllowed(yes, "abd"))
        assertFalse(DraftSettings.picturesAllowed(yes - DraftSettings.PICTURES_LIST, "abc"))
        for (bad in listOf<Any?>(null, false, "true", 1)) assertFalse(DraftSettings.picturesAllowed(yes + (DraftSettings.PICTURES_OK to bad), "abc"), "$bad")
    }

    @Test fun everyCodeOfTheHeroListCanBeSaved() {
        DraftTestData.orSkip()
        val codes = DraftTestData.assets.heroes.byCode.keys
        assertEquals(codes, DraftSettings.read(mapOf(DraftSettings.OWNED to codes)).owned)
        assertTrue(DraftTestData.assets.model.grades.all { DraftSettings.read(mapOf(DraftSettings.MY_GRADE to it)).myGrade == it })
        assertTrue(DraftTestData.assets.model.rules.all { DraftSettings.read(mapOf(DraftSettings.RULE to it)).rule == it })
    }
}
