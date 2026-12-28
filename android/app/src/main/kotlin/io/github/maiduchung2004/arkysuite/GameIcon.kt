package io.github.maiduchung2004.arkysuite

import android.content.Context
import androidx.annotation.DrawableRes

enum class GameIcon(@param:DrawableRes private vararg val pictures: Int) {
    COVENANT(R.drawable.ic_item_covenant_32, R.drawable.ic_item_covenant_40, R.drawable.ic_item_covenant_48, R.drawable.ic_item_covenant_60, R.drawable.ic_item_covenant_72),
    MYSTIC(R.drawable.ic_item_mystic_32, R.drawable.ic_item_mystic_40, R.drawable.ic_item_mystic_48, R.drawable.ic_item_mystic_60, R.drawable.ic_item_mystic_72),
    FRIENDSHIP(R.drawable.ic_item_friendship_32, R.drawable.ic_item_friendship_40, R.drawable.ic_item_friendship_48, R.drawable.ic_item_friendship_60, R.drawable.ic_item_friendship_72),
    SKYSTONE(R.drawable.ic_item_skystone_32, R.drawable.ic_item_skystone_40, R.drawable.ic_item_skystone_48, R.drawable.ic_item_skystone_60, R.drawable.ic_item_skystone_72),
    GOLD(R.drawable.ic_item_gold_32, R.drawable.ic_item_gold_40, R.drawable.ic_item_gold_48, R.drawable.ic_item_gold_60, R.drawable.ic_item_gold_72),
    STAMINA(R.drawable.ic_item_stamina_32, R.drawable.ic_item_stamina_40, R.drawable.ic_item_stamina_48, R.drawable.ic_item_stamina_60, R.drawable.ic_item_stamina_72),
    LEIF(R.drawable.ic_item_leif_32, R.drawable.ic_item_leif_40, R.drawable.ic_item_leif_48, R.drawable.ic_item_leif_60, R.drawable.ic_item_leif_72);

    @DrawableRes
    fun res(ctx: Context, heightDp: Float): Int {
        val needed = Ui.dp(ctx, heightDp)
        val fit = HEIGHTS_PX.indexOfFirst { it >= needed }
        return pictures[if (fit < 0) pictures.lastIndex else fit]
    }

    private companion object {
        val HEIGHTS_PX = intArrayOf(32, 40, 48, 60, 72)
    }
}
