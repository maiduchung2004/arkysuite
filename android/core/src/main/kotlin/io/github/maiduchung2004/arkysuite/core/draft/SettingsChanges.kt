package io.github.maiduchung2004.arkysuite.core.draft

fun MatchContext.withChanges(before: MatchContext, after: MatchContext): MatchContext = MatchContext(
    myGrade = if (after.myGrade != before.myGrade) after.myGrade else myGrade,
    oppGrade = if (after.oppGrade != before.oppGrade) after.oppGrade else oppGrade,
    rule = if (after.rule != before.rule) after.rule else rule,
    owned = owned - (before.owned - after.owned) + (after.owned - before.owned),
)
