# DECISIONS.md — Strategic Memory

## Decision: Kelly Sizing Implementation
- **Decision**: Use dynamic Kelly with 25% fractional
- **Alternatives**: Fixed sizing, fixed percentage
- **Why**: Kelly maximizes growth; fractional reduces variance
- **Trade-offs**: More aggressive than fixed, but mathematically optimal

## Decision: Vault System
- **Decision**: Protect 25% of profits in vault
- **Alternatives**: No vault, full reinvestment
- **Why**: Prevents drawdown erosion
- **Trade-offs**: Slower compound growth, but safer

## Decision: Single-Double Betting
- **Decision**: After win, double position (5% → 10%) then reset
- **Alternatives**: Flat sizing, progressive Kelly
- **Why**: Captures hot streaks, locks profits
- **Trade-offs**: Higher variance during streaks

## Decision: Backtesting Stack
- **Decision**: Use vectorbt + quantstats
- **Alternatives**: Custom backtester, TradingView
- **Why**: Fast, Pythonic, supports portfolio analysis
- **Trade-offs**: Learning curve, optional dependencies

## Decision: Mission Control Architecture
- **Decision**: Separate HTML files vs React app
- **Alternatives**: Single React app
- **Why**: Faster to build, easier to host, no build step
- **Trade-offs**: Less integration, harder to share state

## Decision: Agent Structure
- **Decision**: 4 teams (Developer, Writer, Designer, Researcher)
- **Alternatives**: Flat structure, more specialized
- **Why**: Clear ownership, parallel work streams
- **Trade-offs**: Some overlap, coordination needed
