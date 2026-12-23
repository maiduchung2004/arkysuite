package io.github.maiduchung2004.arkysuite.core.draft

import java.math.BigDecimal
import java.math.RoundingMode
import java.util.Locale
import kotlin.math.abs

object DraftNumbers {
    fun percent(share: Double): String = fixed(share * 100, 0) + "%"

    fun change(winChange: Double): String = (if (isNegative(winChange)) "" else "+") + fixed(winChange * 100, 1)

    fun clock(seconds: Int): String = "${seconds / 60}:" + String.format(Locale.ROOT, "%02d", seconds % 60)

    private fun fixed(value: Double, digits: Int): String =
        (if (isNegative(value)) "-" else "") + BigDecimal(abs(value)).setScale(digits, RoundingMode.HALF_EVEN).toPlainString()

    private fun isNegative(value: Double): Boolean = value < 0 || (value == 0.0 && 1 / value < 0)
}
