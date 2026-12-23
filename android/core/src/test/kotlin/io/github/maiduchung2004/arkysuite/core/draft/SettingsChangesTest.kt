package io.github.maiduchung2004.arkysuite.core.draft

import kotlin.test.assertEquals
import org.junit.Test

class SettingsChangesTest {
    private val stored = MatchContext("champion", "gold", "rta_cs_dodge_down_desc", setOf("c1001", "c1002"))

    @Test fun onlyWhatChangedIsReplaced() {
        assertEquals(stored, stored.withChanges(MatchContext("legend"), MatchContext("legend")))
        assertEquals(stored.copy(oppGrade = null, rule = null), stored.withChanges(stored, stored.copy(oppGrade = null, rule = null)))
        assertEquals(stored.copy(myGrade = "legend"), stored.withChanges(MatchContext(), MatchContext("legend")))
    }

    @Test fun heroesTickedInTheMeantimeStay() {
        val before = stored
        val afterTheDraft = before.copy(owned = before.owned + "c1003")
        val tickedInTheApp = before.copy(owned = before.owned - "c1001" + "c1009")
        assertEquals(setOf("c1002", "c1003", "c1009"), tickedInTheApp.withChanges(before, afterTheDraft).owned)
    }
}
