# Tag vocabulary

Starter typed booru-style tag vocabulary. Edit this file freely to rename, delete, move, or add tags,
then run `saved-library-tags vocab` to re-apply it to every analyzed item. Each item keeps the model's
original tags in `tags_raw`, so re-applying the vocabulary never loses data.

How to read a line (indented lines under a `## type (open|closed)` heading are read by `tags.py vocab`; text in
parentheses is a note and ignored):

    canonical_tag = other spellings that get folded into it        > parent tags it automatically adds

A tag's heading decides its type: a tag written under another type is moved here. An alias is looked up in the tag's
own type first, then in any type.

## Why a vocabulary is needed

The free pass produced about 4,000 distinct tags for 144 posts. Most are the same idea spelled differently
(`hard_cut`, `cut`, `quick_cuts`, `fast_cuts`, `rapid_cuts`, `fast_cutting`, `fast_paced_cuts`...), and 180 tags
showed up under two or more types (`call_to_action` under five). Search only works if each idea has one name and one type.

## Rules (proposed)

1. Each tag has exactly one type. The lists below decide which.
2. **Closed types**: format, editing, audio, tone, intent, meta. Tags not listed here are kept but reported by
   `tags.py vocab` as proposals, so you can fold them in or add them here.
3. **Open types**: subject, technique, tool. Any specific tag is allowed (there will be thousands), but the listed
   spellings and parents are enforced.
4. Scene clutter is kept: booru-style, everything visible is tagged by default.
5. Hardware seen but not used as a tool (`smartphone`, `laptop`, `microphone`, `tablet`) is not a `tool` tag:
   `tags.py vocab` moves it to subject.
6. Names of shows, games and characters are `subject`. Software, sites and products actually used or shown are `tool`.

---

## format (closed): how the post is built

    talking_head = monologue, direct_address, advice_video, commentary
    skit = comedy_skit, comedy_sketch, parody, narrative_short, short_film, narrative
    pov
    screen_recording = screencast, screen_capture, screen_walkthrough, software_demo, tech_demo
    tutorial = step_by_step_tutorial, tips_and_tricks, educational_breakdown, workflow_breakdown, process_showcase, how_to, step_by_step, breakdown
    split_screen_breakdown = split_screen (as format), side_by_side, side_by_side_comparison, comparison, split_screen_comparison
    before_and_after = transformation_reveal, before_after_comparison, transformation
    countdown_list = listicle, checklist
    showcase = art_showcase, character_showcase, product_showcase, portfolio_showcase
    product_demo = product_review, demonstration, live_demo, promotional_video
    montage = b_roll_montage, compilation, fan_edit (also adds meta fan_edit)
    meme = relatable_meme, image_macro, image_meme, internet_meme, meme_format
    image_post = static_image, single_image, still_image, photo_post, screenshot, social_media_post, infographic
    slideshow = carousel, slide_presentation
    comment_reply
    case_study
    reaction_video
    prank_video = prank, caught_on_camera
    process_video = making_of, process_timelapse
    vlog = daily_vlog, vlog_style
    selfie_video = selfie_cam
    behind_the_scenes = bts
    video_essay = explainer_video, educational_video
    lookbook, comic_strip, animated_short, announcement_video = announcement
    call_to_action_outro = cta_outro
    performance_video = music_video, dance_video, lip_sync, music_performance
    storytime
    timeline_reveal
    sales_pitch

## editing (closed): cuts, camera and motion

    hard_cut = cut, smash_cut
    jump_cut = jump_cuts
    fast_cuts = quick_cuts, rapid_cuts, fast_cutting, fast_paced_cuts, fast_paced_cutting, fast_paced, fast_pacing, fast_paced_editing
    no_cuts = single_take, single_shot, continuous_shot, continuous_take, uncut, one_take
    static_shot = static_framing, static_frame, static_camera, still_frame
    handheld_camera = handheld_shot
    match_cut
    beat_sync = cut_on_beat, beat_cut, rhythmic_editing, beat_matching
    punch_in = push_in, zoom_in
    zoom_out
    whip_pan
    camera_move = camera_pan, panning_shot, camera_tilt, tracking_shot, pan
    speed_ramp
    slow_motion
    motion_blur
    text_overlay = on_screen_text, overlay_text, static_text_overlay, centered_text, has_text_overlay, has_on_screen_text, has_onscreen_text
    kinetic_typography = animated_captions, animated_subtitles, word_by_word_captions, dynamic_captions, text_highlighting, kinetic_subtitles   > text_overlay
    captions = subtitles, on_screen_captions, subtitle_overlay
    graphic_overlay = graphics_overlay, on_screen_graphics, pop_up_graphics, image_overlay, ui_overlay, b_roll_overlay
    split_screen = split_screen_composition, split_screen_layout
    picture_in_picture
    fade = fade_to_black, fade_out
    flash_transition
    seamless_loop = looping_video, loop
    face_blur
    shot_reverse_shot, freeze_frame, title_card, letterboxing
    insert_shot = cutaway
    camera_shake = shaky_camera
    glitch_effect = glitch_transition
    wipe_transition, cut_to_black
    close_up = closeup, close_up_shot, extreme_close_up, medium_close_up
    medium_shot, wide_shot = wide_angle_shot, establishing_shot
    macro_shot, low_angle_shot, high_angle_shot, overhead_shot = top_down_view, birds_eye_view

## audio (closed)

    voiceover = voiceover_narration, male_voiceover, female_voiceover, english_voiceover, indonesian_voiceover
    on_camera_speech = dialogue, live_audio, spoken_word
    no_speech = no_voiceover
    music_only                                                     > no_speech, background_music
    background_music = instrumental_music, instrumental, instrumental_beat
    no_music = no_background_music
    no_audio = silent, no_sound
    trending_audio
    sound_effects = sfx_layering, ambient_sfx, foley_audio
    song_with_lyrics = english_lyrics, rap_vocals, vocal_sample, vocal_chops, english_vocals
    lang_english = english_speech, spoken_english, english_audio, english_language, english
    lang_indonesian = indonesian_speech, spoken_indonesian, indonesian_language, indonesian_text
    genre_hip_hop = hip_hop_music, hip_hop_beat, hip_hop, trap_beat, rap_music, 808_bass
    genre_electronic = electronic_music, electronic_beat, electronic_dance_music, electronic_synth, electronic_pop, synth_bass, synth_music, electronic_background_music
    genre_ambient = ambient_synth, ambient_music
    genre_acoustic = acoustic_music, acoustic_guitar, piano_music
    genre_lofi = lofi_beat, lo_fi_hip_hop, lofi
    genre_chiptune = chiptune
    genre_pop = pop_music
    mood_upbeat = upbeat_music
    mood_dramatic = dramatic_music
    laughter, shouting = screaming
    male_vocals = male_voice, male_vocalist
    female_vocals = female_voice, female_vocalist
    singing = sung_vocals
    lang_japanese = japanese_speech, japanese_audio
    genre_rock = rock_music, indie_rock
    genre_indie_pop = indie_pop
    genre_rnb = rnb, r_and_b
    genre_orchestral = orchestral_music, cinematic_music
    licensed_music
    whoosh_sfx = whoosh
    bass_drop
    ambient_sound = ambient_noise, room_tone
    mood_melancholic = melancholic_music, sad_music

## tone (closed)

    humorous = comedic, funny, joke, lighthearted, amusing, witty, comedy
    playful = mischievous, quirky
    satirical = satire, ironic, sarcastic, parody
    deadpan
    absurd = absurdist, chaotic
    relatable
    wholesome = cozy, friendly, welcoming
    sincere = candid, emotional, empathetic
    informative = educational, instructional, instructive, analytical, helpful
    pragmatic = direct, serious, professional, authoritative, focused
    casual = laid_back, conversational
    aesthetic = stylish, artistic, visually_pleasing
    creative
    reflective = introspective, philosophical, thoughtful
    self_deprecating
    satisfying = oddly_satisfying
    critical = cynical, provocative
    somber = moody, dark
    awkward = cringe
    mysterious = eerie
    surreal
    hype = hyped, energetic, enthusiastic, urgent, upbeat, intense
    motivational = inspiring, inspirational, aspirational, encouraging
    confident = proud, cool, flex
    dramatic = cinematic, melodramatic
    nostalgic
    melancholic = contemplative
    calm = chill, peaceful
    romantic
    promotional = commercial, persuasive
    rant

## intent (closed): why it was posted

    entertain = amuse, humor, joke, relatable_humor, relate, parody, make_laugh, share_humor, relatable_content, relatability
    personal_branding = build_audience, gain_followers, brand_building
    provoke_thought = evoke_emotion, social_commentary, critique, criticize, expose
    teach = educate, inform, instruct, advise, demonstrate, show_process, warn, explain, demystify
    inspire = motivate
    showcase = portfolio_display, share_experience, storytelling
    flex
    sell = promote, promote_tool, client_acquisition, recommend, brand_awareness, promote_app, advertise, recruit
    lead_magnet = lead_generation ("comment X and I'll send it")
    save_bait
    share_bait
    engagement_bait = drive_engagement, engage, viral_reach, call_to_action, community_engagement, comment_bait, audience_engagement
    announce = introduce
    raise_awareness

## meta (closed): facts about the post, not its content

    has_subtitles          / no_subtitles
    has_tutorial_steps     / no_tutorial_steps = no_tutorial
    has_call_to_action = call_to_action
    depth_spark            (an idea in passing, not enough to follow)
    depth_walkthrough      (enough detail to reproduce)
    low_information
    text_heavy
    ad = promotional_content, commercial, sponsored_content, sponsored
    repost = watermark_present, user_generated_content, watermark, watermarked
    has_call_to_action_in_caption = call_to_action_in_caption
    original_animation, fan_art, gameplay_footage, meme_template, shitpost, caption_dependent
    has_voiceover
    original_content
    ai_generated
    real_footage = live_action
    fan_edit
    verified_creator
    indonesian_creator
    still_image_post = static_image, static_graphic, single_image
    needs_rewatch          (model was unsure; added by the pipeline, not the model)

---

## subject (open): spellings and parents to enforce

    ai = artificial_intelligence
    ai_agent                                                       > ai
    vibe_coding                                                    > ai, programming
    prompt_engineering (move here from technique when it is the topic)   > ai
    programming = software_engineering, coding                    > tech
    web_development = frontend_development                         > programming
    cybersecurity                                                  > tech
    ui_design = user_interface, ui_mockup                          > design
    ux_design                                                      > design
    web_design = landing_page_design                               > design
    graphic_design                                                 > design
    branding = brand_identity, visual_identity                     > design
    typography                                                     > design
    game_dev = game_development                                    > gaming
    game_feel                                                      > game_dev
    roblox                                                         > gaming
    gaming = video_games, pc_gaming
    animation_2d = 2d_animation                                    > animation
    animation_3d = 3d_animation                                    > animation
    modeling_3d = 3d_modeling, 3d_character                        > 3d
    character_animation = character_rigging                        > animation
    motion_design = motion_graphics                                > animation
    vfx = visual_effects, cgi, compositing
    video_editing = post_production
    sound_design = foley, audio_production
    digital_art = digital_illustration, illustration, vector_art, concept_art
    pixel_art                                                      > digital_art
    character_design                                               > digital_art
    anime = anime_art, anime_style, anime_character, manga_style
    cosplay
    relationships = relationship, dating, dating_advice, relationship_advice, romance, couple, heartbreak, relationship_humor
    self_improvement = personal_growth, mindset, discipline, motivation, confidence, skill_building
    productivity = habit_tracker, workflow_automation, automation
    business = entrepreneurship, startup, pricing_strategy, cold_email, lead_generation
    career = career_advice, corporate_life
    student_life
    mental_health = psychology
    desk_setup = home_studio, mechanical_keyboard
    fashion = streetwear, menswear
    indonesia = indonesian_culture
    pop_culture
    interior_design, architecture

## technique (open): spellings to enforce

Camera, cut and caption words (`text_overlay`, `kinetic_typography`, `single_take`, `close_up`, `beat_sync`,
`camera_tilt`...) are **editing**, never technique. Structure words (`talking_head`, `skit`, `listicle`,
`screen_recording`, `before_and_after`) are **format**. Technique keeps only methods someone could learn and apply:

    color_grading, compositing, chroma_key = green_screen, motion_tracking = camera_tracking
    graph_editor, real_time_rendering = viewport_preview, 3d_simulation
    foley_recording, pitch_shifting, audio_layering
    photo_collage = collage_art, color_blocking, data_visualization
    hook_curiosity = curiosity_hook, visual_hook
    hook_bait_and_switch = bait_and_switch, misdirection, subverted_expectation
    comedic_timing, juxtaposition = visual_juxtaposition
    hit_stop, screen_shake, squash_and_stretch                    > game_feel   (game-feel methods)

## tool (open): spellings to enforce

    claude = claude_ai
    x_twitter = twitter, x_platform
    after_effects = adobe_after_effects
    illustrator = adobe_illustrator
    vs_code = visual_studio_code
    windows = windows_11
    linux                 ; arch_linux > linux
    roblox_studio         (roblox the platform is a subject)
    blender, davinci_resolve, unreal_engine, cursor, chatgpt, github, notion, discord

---

## Defaults (edit freely and re-run `saved-library-tags vocab`)

1. Scene clutter: kept, everything visible (the user asked for dense booru-style tags).
2. Music genre and mood tags: kept (the Omni listening pass produces them on purpose).
3. Shot sizes (`close_up`, `medium_shot`...): all kept, as editing tags.
4. Missing subject topics: none added; subject is open, so new topics stay as the model wrote them.
