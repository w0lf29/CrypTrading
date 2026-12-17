# CrypTrading interface

## Information hierarchy

Keep the simulation state, one session selector and the purchase toggle in the header. The overview prioritizes prices and their 24-hour changes. Use a single asset selector for each view. Show the selected market with a visible underline and an accessible state. Keep portfolio rows, the latest decision and news close to the chart.

Show the current session separately from the creation form. Open Settings on General unless a section is explicitly linked. Place the stop action with the selected session’s settings and confirm the session name before stopping.

## Visual system

Use the variables in dashboard/edition.css. Day mode uses cream paper (#faf3df), deep green ink (#102e27) and burnt orange (#a6440c). Night mode uses a dark green background and copper accents. Newsreader carries headings and primary figures, Inter carries body text and Fragment Mono carries technical labels. The image serves the fonts locally.

Use the same contour mark in the header, loading state and browser icons. Keep decorative contours below the line chart and omit them in candlestick mode. Distinguish the live midpoint from completed hourly candles. Pair color with a sign, label or icon for every change in value or status.

## Interaction checks

Test keyboard focus, dialog dismissal, loading and error states. Check French and English labels at narrow widths. Allow tables to scroll inside their own region. Keep the surrounding page within the viewport. Verify that changing the session, refreshing and using browser history preserve the intended context.
