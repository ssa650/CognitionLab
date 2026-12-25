# Architecture

CognitionLab extends Inspect AI through public interfaces. Each sample owns
its memory, goals, action budget and simulation. The experimental unit is a
stimulus or linked family. Trials are nested in that unit. Conditions share
stimuli, seeds and declared ceilings. Answers and human frequencies remain
in the scorer. Controllers see only observations and explicit feedback.

A bounded environment separates model proposals from applied actions.
Memory reads, control transitions, tool outcomes and reported confidence are
observable. These computational variables cannot establish subjective experience.
The research export omits private reasoning and raw API payloads. Inspect
View handles native offline traces. The local workstation focuses on condition
comparisons and state inspection.
