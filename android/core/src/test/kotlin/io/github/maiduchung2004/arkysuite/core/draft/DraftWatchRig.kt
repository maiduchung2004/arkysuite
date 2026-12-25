package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.bot.BotLog
import io.github.maiduchung2004.arkysuite.core.bot.Clock
import io.github.maiduchung2004.arkysuite.core.bot.FrameSource
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent

class Scene(val reading: BoardReading?, val screen: ScreenReading = ScreenReading.NOTHING) : Img(1, 1, 3, ByteArray(3)) {
    companion object {
        val NOTHING = Scene(null)

        fun of(screen: PreDraftScreen, firstPick: Side? = null, rank: OpponentRank? = null) = Scene(null, ScreenReading(screen, firstPick, rank))
    }
}

object SceneReader : DraftReader, PreDraftReader {
    override fun label(canon: Img): LabelReading = (canon as Scene).reading.let { LabelReading(it?.stage, it?.stageScore ?: 0.0) }

    override fun read(canon: Img, label: LabelReading, known: BySide<List<String?>>?): BoardReading? = (canon as Scene).reading

    override fun read(canon: Img, stage: Stage?): ScreenReading = (canon as Scene).screen
}

class SimpleAdviser : DraftAdviser {
    val asked = ArrayList<Pair<Board?, MatchContext>>()

    override fun view(board: Board?, context: MatchContext): DraftAdvice {
        asked += board to context
        return when {
            board == null || board.upcoming ->
                DraftAdvice(AdviceKind.PREBAN, Phrase("preban_title"), rows = listOf(AdviceRow.Preban("c1000", 0.3, 0.8, "30%", "80%")))
            DraftAdvisor.finished(board) -> DraftAdvice(AdviceKind.PREPARE)
            board.stage == Stage.BAN && Side.entries.none { null in board.picks[it] } -> DraftAdvice(
                AdviceKind.BAN, Phrase("turn_ban"),
                rows = listOf(AdviceRow.Ban("c2001", 0.4, 0.02, "+2.0", 500, null, 0.55, "55%", null)),
            )
            board.stage == Stage.MY_TURN -> DraftAdvice(AdviceKind.PICK, Phrase("turn_me_one"), rows = listOf(pick("c1009", "threat_low")))
            else -> DraftAdvice(AdviceKind.OPP_PICK, Phrase("turn_opp_one"), rows = listOf(pick("c2009", "threat_high")))
        }
    }

    private fun pick(hero: String, threat: String) = AdviceRow.Pick(hero, 0.2, 0.03, "+3.0", 900, null, Phrase(threat), null)
}

class DraftWatchRig(
    settings: MatchContext = MatchContext(),
    reader: DraftReader = SceneReader,
    screens: PreDraftReader = SceneReader,
    adviser: DraftAdviser = SimpleAdviser(),
    heroes: HeroList = HEROES,
) : Clock, Sleeper, BotLog, FrameSource, DraftGeometry, DraftWatchListener {
    var bell = true
    val views = ArrayList<DraftView>()
    val saved = ArrayList<MatchContext>()
    val pauses = ArrayList<Long>()
    var draftScreensRead = 0
        private set
    var measuredAgain = 0
        private set
    private val played = ArrayList<DraftSound>()
    private val events = ArrayList<LogEvent>()
    private var pictures: Iterator<() -> Img?> = emptyList<() -> Img?>().iterator()
    private var ms = 0L

    var counts = 0
        private set

    val watch = DraftWatch(this, this, reader, screens, adviser, heroes, RULES, settings, this, this, this, { bell }, this, { counts++ })

    val now: Double get() = ms / 1000.0
    val view: DraftView get() = views.last()
    val sounds: List<DraftSound> get() = played
    val clock: String? get() = watch.tracker.timeLeft(now)?.let(DraftNumbers::clock)
    val log: List<Pair<String, List<String>>> get() = events.filter { it.level != Level.TRACE }.map { it.key to it.args }
    val traces: List<String> get() = events.filter { it.level == Level.TRACE }.map { it.args.single() }

    fun forgetSounds() = played.clear()

    fun step(picture: Img?, seconds: Double = 0.25): Boolean {
        ms += Math.round(seconds * 1000)
        return watch.feed(now, picture)
    }

    fun feed(seconds: Double, picture: Img?, period: Double = 0.25) = repeat(Math.round(seconds / period).toInt()) { step(picture, period) }

    fun run(vararg script: () -> Img?): DraftEnd {
        pictures = script.iterator()
        return watch.run()
    }

    override val geometry: Geometry? get() = null

    override fun grab(): Img? {
        if (pictures.hasNext()) return pictures.next()()
        watch.stop()
        return null
    }

    override fun nowMs(): Long = ms

    override fun wallMs(): Long = 0

    override fun sleep(ms: Long) {
        this.ms += ms
        pauses += ms
    }

    override fun log(e: LogEvent) {
        events += e
    }

    override fun draftScreenRead() {
        draftScreensRead++
    }

    override fun measureAgain() {
        measuredAgain++
    }

    override fun show(view: DraftView) {
        views += view
    }

    override fun play(sound: DraftSound) {
        played += sound
    }

    override fun save(settings: MatchContext) {
        saved += settings
    }

    companion object {
        val RULES = listOf("rta_cs_dodge_down_desc", "rta_cs_new_rule_10_desc")
        val HEROES = HeroList(
            listOf("c1", "c2").flatMap { side ->
                (0..11).map { at ->
                    HeroInfo("$side%03d".format(at), "Hero $side-$at", HeroElement.entries[at % HeroElement.entries.size], HeroRole.entries[at % HeroRole.entries.size])
                }
            },
        )
    }
}
