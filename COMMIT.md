# feat: clock views for reading from a distance, light switches and playback in the filter test

- Treat switches that are named in the options as light, so that commands about light can switch them on
- Show NICHT ALS LICHT if a command about light would switch on any other switch
- Replace the deprecated device registry property `config_entries` with `config_entry_id`
- Add three clock views with large digits; swiping up or down on the clock changes the view, the choice is stored on each device
- Remove the stardate
- Play the recorded sentences of the filter test with each level of the noise filter
