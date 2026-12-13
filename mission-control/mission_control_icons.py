"""The knowledge deities' pictograms, each drawn from a symbol of the deity's own tradition.

Line drawings on a 24 x 24 grid, in the Lines style (one stroke colour, round ends, no fill except small dots):
ICONS[name] = (symbol, svg body). svg(name, colour) gives the whole picture."""

D = 'fill="currentColor" stroke="none"'          # a small solid dot

ICONS = {
    # ---- Akan
    "Abena Motianim": ("Nyansapo, the Adinkra wisdom knot",
        '<path d="M12 9.3 14.7 12 12 14.7 9.3 12z"/>' + ''.join('<path transform="rotate(%d 12 12)" d="M9.3 12C4.5 12 2.3 7.5 4.8 4.8S12 4.5 12 9.3"/>' % a for a in (0, 90, 180, 270))),
    "Anansi": ("the spider",
               '<ellipse cx="12" cy="13.5" rx="3" ry="3.6"/><circle cx="12" cy="8.2" r="1.7"/>'
               '<path d="M9.4 11.5 5 8.5 3 10M9.2 13.5H4.5L3 15M9.4 15.3l-4 3.2-.6 2.5M10 17l-2.5 3.5'
               'M14.6 11.5 19 8.5l2 1.5M14.8 13.5h4.7L21 15M14.6 15.3l4 3.2.6 2.5M14 17l2.5 3.5"/>'),
    # ---- Egyptian
    "Neith": ("her crossed arrows on a shield",
              '<ellipse cx="12" cy="12" rx="5" ry="8.5"/><path d="M5 5l14 14M19 5 5 19"/>'
              '<path d="M5 5h2.6M5 5v2.6M19 5h-2.6M19 5v2.6"/>'),
    "Thoth": ("the scribe's palette: he is scribe of the gods",
        '<rect x="8" y="3" width="7" height="18" rx="1"/><circle cx="10.2" cy="6" r="1.1"/>''<circle cx="12.8" cy="6" r="1.1"/><path d="M11.5 9.5v8.5"/>''<path d="M15 8c2.5 0 3.5 1.5 3.5 3.5V14"/><path d="M17 14h3l-.5 4.5h-2z"/>'),
    "Sia": ("the heart, ib",
            '<path d="M9 5h6M9.5 5v2.5C6 9 5.5 13 7 16.5S10 21 12 21s3.5-1 5-4.5S18 9 14.5 7.5V5"/>'
            '<path d="M7.5 9.5 5 8.5M16.5 9.5l2.5-1"/>'),
    "Isis": ("the throne she wears",
             '<path d="M8 3v18h10v-7h-6V3z"/><path d="M8 17h4"/>'),
    "Seshat": ("her seven-pointed star under the bow",
               '<path d="M6 4.5c2 2.5 10 2.5 12 0"/><path d="M12 6.5v15"/>'
               '<path d="M12 8.5v8M8.3 10.2l7.4 4.6M8.3 14.8l7.4-4.6M9.5 9l5 7.5M14.5 9l-5 7.5"/>'
               '<circle cx="12" cy="12.5" r="1"/>'),
    # ---- Mesoamerican
    "Quetzalcoatl": ("the feathered serpent",
                     '<path d="M4 19c3 0 3.5-4 6.5-4s3 4 6 4 2.5-6 .5-9"/><circle cx="17" cy="8" r="2.5"/>'
                     '<path d="M19.4 7.5 21.5 8M15.5 5.8l-1.5-3M17.5 5.6V2.5M19 6.2l1.5-2.7"/>'
                     '<path d="M7 16.5 6 14M10 15l-.5-2.7M13.5 16.5l1-2.5"/>'),
    # ---- Haitian Vodou
    "Papa Legba": ("the crossroads and his cane",
                   '<path d="M12 3v18M3 12h18"/><path d="M12 3c0-1 1.5-1 2.2 0"/>'
                   '<circle cx="6.5" cy="6.5" r="1.3"/><circle cx="17.5" cy="6.5" r="1.3"/>'
                   '<circle cx="6.5" cy="17.5" r="1.3"/><circle cx="17.5" cy="17.5" r="1.3"/>'),
    # ---- Chinese
    "Wenchang Wang": ("the writing brush",
                      '<path d="M19 3 10 12"/><path d="M10 12c-2 0-4 1.5-4.5 4S4 20 3 21c2.5 0 5-.5 6.5-2.5S11 14 12 14z"/>'
                      '<path d="M9.2 12.8l2 2"/>'),
    "Kui Xing": ("the Big Dipper, his stars",
                 '<path d="M3 6l4.5 2 4 .5 3 3.5v4.5l5.5 1.5 1-4.5-5 -1.5"/>'
                 '<circle cx="3" cy="6" r="1.1" ' + D + '/><circle cx="7.5" cy="8" r="1.1" ' + D + '/>'
                 '<circle cx="11.5" cy="8.5" r="1.1" ' + D + '/><circle cx="14.5" cy="12" r="1.1" ' + D + '/>'
                 '<circle cx="14.5" cy="16.5" r="1.1" ' + D + '/><circle cx="20" cy="18" r="1.1" ' + D + '/>'
                 '<circle cx="21" cy="13.5" r="1.1" ' + D + '/>'),
    "Zhuyu Xingjun": ("the examiner's seal",
                      '<rect x="5" y="14" width="14" height="5" rx="1"/><path d="M9 14v-3h6v3"/>'
                      '<circle cx="12" cy="7" r="3"/><path d="M8 21h8"/>'),
    "Guan Yu": ("his guandao, the crescent blade",
        '<path d="M3.5 21 12 12"/><path d="M11 12.5c6.5.5 10.5-3.5 8.5-10 0 4.5-3.5 7.5-8 7.5z"/>''<path d="M11.5 10 9.5 8M5 19.5l1.5 1.5"/>'),
    "Lu Dongbin": ("his fly-whisk",
                   '<path d="M17 3 11 12"/><path d="M11 12c-1 3-2 6-5 9M11 12c-2 2-5 4-8 4.5M11 12c-.5 3 0 6-1 9'
                   'M11 12c-2 1-4 4-6.5 7"/><path d="M10 11.3l2 1.3"/>'),
    "Laozi": ("the taiji",
              '<circle cx="12" cy="12" r="9"/><path d="M12 3a4.5 4.5 0 0 0 0 9 4.5 4.5 0 0 1 0 9"/>'
              '<circle cx="12" cy="7.5" r=".9" ' + D + '/><circle cx="12" cy="16.5" r=".9"/>'),
    "Bao Zheng": ("the crescent on Judge Bao's brow",
                  '<path d="M5 9c0-4 3-6 7-6s7 2 7 6v4c0 4.5-3 8-7 8s-7-3.5-7-8z"/>'
                  '<path d="M10.5 6.2a2 2 0 1 0 3 0 2.6 2.6 0 0 1-3 0"/><path d="M9 12h1.5M13.5 12H15M10 17h4"/>'),
    # ---- Buddhist
    "Manjushri": ("the flaming sword of wisdom",
                  '<path d="M12 21v-3M9 18h6M12 18V8"/><path d="M12 8c-2-1.5-2-4 0-6 2 2 2 4.5 0 6"/>'
                  '<path d="M10 9.5 12 8l2 1.5"/>'),
    # ---- Greek
    "Apollo": ("the lyre",
        '<path d="M8.5 20C3.5 16 3.5 10 7 7c1-1 .5-3-1-3.5M15.5 20c5-4 5-10 1.5-13-1-1-.5-3 1-3.5"/>''<path d="M6.8 7.5h10.4M8.5 20h7M10 7.5V20M12 7.5V20M14 7.5V20"/>'),
    "Athena": ("the owl",
               '<path d="M6 6c1 1 2 1.5 6 1.5S17 7 18 6v8c0 4-3 7-6 7s-6-3-6-7z"/>'
               '<circle cx="9.3" cy="11" r="2"/><circle cx="14.7" cy="11" r="2"/>'
               '<path d="M12 13v1.6M10 18l2 1 2-1"/>'),
    "Coeus": ("the axis of the heavens",
              '<circle cx="12" cy="12" r="7"/><path d="M8 3.5 16 20.5"/><ellipse cx="12" cy="12" rx="7" ry="2.5"/>'
              '<circle cx="8" cy="3.5" r=".9" ' + D + '/>'),
    "Hermes": ("the caduceus",
               '<path d="M12 3v18"/><path d="M12 5c-3 0-6-2-8-1.5 2 2.5 5 3 8 3M12 5c3 0 6-2 8-1.5-2 2.5-5 3-8 3"/>'
               '<path d="M9 9c0 2 6 2 6 4.5S9 16 9 18s3 2 3 2M15 9c0 2-6 2-6 4.5S15 16 15 18s-3 2-3 2"/>'),
    "Metis": ("the drop of the deep sea, her mother's waters",
              '<path d="M12 3c3 4.5 6 7.5 6 11a6 6 0 0 1-12 0c0-3.5 3-6.5 6-11"/>'
              '<path d="M8.5 14.5c1 1 2.5 1 3.5 0s2.5-1 3.5 0"/>'),
    "Mnemosyne": ("the pool of memory",
                  '<ellipse cx="12" cy="15" rx="9" ry="4"/><ellipse cx="12" cy="15" rx="5" ry="2"/>'
                  '<path d="M12 4v6M9.5 8 12 10.5 14.5 8"/>'),
    "Phoebe": ("the bright crescent moon",
               '<path d="M15 3a9 9 0 1 0 6 13 7.5 7.5 0 0 1-6-13"/>'
               '<circle cx="18.5" cy="5" r=".9" ' + D + '/><circle cx="20.5" cy="9.5" r=".6" ' + D + '/>'),
    "Nous": ("the circled point, the one mind",
             '<circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="1.3" ' + D + '/>'
             '<path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8'
             'M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/>'),
    # ---- Hindu
    "Saraswati": ("the veena",
                  '<circle cx="7" cy="17" r="4"/><circle cx="18" cy="5" r="2.3"/><path d="M9.8 14.2 16.2 6.8"/>'
                  '<path d="M8.3 15.8 16.9 6.1"/><path d="M11.5 12.5l1.2 1M13.5 10.2l1.2 1"/>'),
    "Ganesha": ("the elephant",
        '<path d="M8.5 12V7.5C8.5 5 10 3.5 12 3.5s3.5 1.5 3.5 4V12"/>''<path d="M8.5 6.5C5 4.5 2.5 6.5 3 9.5s3 4.5 5.5 3M15.5 6.5c3.5-2 6 0 5.5 3s-3 4.5-5.5 3"/>''<path d="M12 10c0 3-1 5 0 7.5s2.6 2.2 3.2.6M8.5 12c0 1 1 1.8 2.3 2.2M15.5 12c0 1-1 1.8-2.3 2.2M10.4 13.8l-1 2.4"/>''<circle cx="10.4" cy="8.5" r=".75" ' + D + '/><circle cx="13.6" cy="8.5" r=".75" ' + D + '/>'),
    "Kartikeya": ("the vel, his spear",
                  '<path d="M12 22V11"/><path d="M12 2c3 3 3.5 6.5 0 9-3.5-2.5-3-6 0-9z"/><path d="M12 6v3"/>'
                  '<path d="M9.5 13h5"/>'),
    "Brihaspati": ("Jupiter, his planet",
                   '<path d="M5 6c2-2 6-2 6 1.5S7 13 5 15h13"/><path d="M15 4v17"/>'),
    "Shukra": ("Venus, his planet",
               '<circle cx="12" cy="8.5" r="5.5"/><path d="M12 14v8M8.5 18.5h7"/>'),
    "Dakshinamurti": ("the banyan tree he teaches under",
        '<path d="M5 12C2.5 12 2 8.5 4.5 7.8c0-2.8 3-4.3 5-3 1-2 4-2 5 0 2-1.3 5 .2 5 3 2.5.7 2 4.2-.5 4.2z"/>''<path d="M12 12v9M9.5 21h5M7 12v6M17 12v6M9.5 12v3.5M14.5 12v3.5"/>'),
    "Vidya Lakshmi": ("the lotus",
                      '<path d="M12 4c2.5 2.5 3 6 0 10-3-4-2.5-7.5 0-10z"/>'
                      '<path d="M11 13.5C8 13 5 11 3.5 8.5c0 4 2 7 8.5 7.5M13 13.5c3-.5 6-2.5 7.5-5 0 4-2 7-8.5 7.5"/>'
                      '<path d="M5 19.5h14M8 17.5c2 1 6 1 8 0"/>'),
    "Hayagriva": ("the horse",
                  '<path d="M9 21c0-4 1-6 2.5-8L8 13l-3-2 4-5c1-2.5 3-3.5 6-3.5 3.5 0 5 3 5 6.5 0 5-3 9-3 12"/>'
                  '<path d="M15 3.5 17 2M12.5 4l.5-2"/><circle cx="12" cy="7.5" r=".8" ' + D + '/>'),
    "Gayatri": ("the lamp, the light she is hymned for",
                '<path d="M4 14c2 4 14 4 16 0z"/><path d="M12 17.5V20M8.5 21h7"/>'
                '<path d="M12 12c-1.8-1.5-1.8-4 0-7 1.8 3 1.8 5.5 0 7"/><path d="M17 14c1.5-1 2.5-1 3 0"/>'),
    "Savitri": ("the rising sun",
                '<path d="M6 16a6 6 0 0 1 12 0"/><path d="M2 16h20M5 20h14"/>'
                '<path d="M12 4v3M4.2 8.2l2 2M19.8 8.2l-2 2M2.5 12.5h2.5M19 12.5h2.5"/>'),
    # ---- Japanese
    "Benzaiten": ("the biwa",
                  '<path d="M14.5 9.5c-4-1-9 2.5-9 7.5 0 3 2 4 4 4 5 0 7.5-5 6.5-9z"/><path d="M14.5 9.5 19 5"/>'
                  '<path d="M18 3.5l3 3M9 18.5l6.5-7"/><circle cx="10.5" cy="14" r="1"/>'),
    "Fukurokuju": ("the scroll tied to his staff",
                   '<path d="M8 3v18"/><path d="M8 6c0-1.5 1-2 2-2s1.5.5 1.5 1.5"/>'
                   '<rect x="11" y="8" width="8" height="10" rx="1"/><path d="M8 10h3M13.5 11h3M13.5 13.5h3'
                   'M13.5 16h2"/>'),
    "Kuebiko": ("the scarecrow",
                '<path d="M12 9v12M4 12h16"/><circle cx="12" cy="7" r="2.5"/><path d="M7 4.5h10M9 4.5c0-2 6-2 6 0"/>'
                '<path d="M4 12l-1 2M20 12l1 2M9 21h6"/>'),
    "Omoikane": ("the eight-sided mirror of his plan",
                 '<path d="M9 3h6l5 5v6l-5 5H9l-5-5V8z"/><circle cx="12" cy="11" r="4"/><path d="M12 19v3M9 22h6"/>'),
    "Tenjin": ("the plum blossom",
               '<circle cx="12" cy="5.8" r="3"/><circle cx="17.9" cy="10.1" r="3"/><circle cx="15.7" cy="17" r="3"/>'
               '<circle cx="8.3" cy="17" r="3"/><circle cx="6.1" cy="10.1" r="3"/>'
               '<circle cx="12" cy="12" r="1.2" ' + D + '/>'),
    # ---- Nabataean
    "Al-Kutbay": ("the reed pen and inkwell",
                  '<path d="M5 15h8l-1 6H6z"/><path d="M5 15c0-1.5 1.5-2.5 4-2.5s4 1 4 2.5"/>'
                  '<path d="M9 12.5 19 2.5l1.5 1.5L11 13.5"/>'),
    # ---- Mesopotamian
    "Enki": ("the flowing vase, with its two streams",
        '<path d="M10 8h4M10.5 8c-2 1.5-2.5 4-1.5 6 .8 1.5 5.2 1.5 6 0 1-2 .5-4.5-1.5-6M10.5 15.8 10 18h4l-.5-2.2"/>''<path d="M11 8C8 4.5 4.5 5 4.5 8c0 2-1.5 3-1 5s-1 3.5-.5 5.5M13 8c3-3.5 6.5-3 6.5 0 0 2 1.5 3 1 5s1 3.5.5 5.5"/>''<path d="M8 21h8"/>'),
    "Nabu": ("the stylus, his emblem",
             '<path d="M10 3h4l-.5 3h-3z"/><path d="M12 6v11"/><path d="M7 17h10l1 4H6z"/>'),
    "Ninimma": ("the clay tablet",
                '<rect x="5" y="3" width="14" height="18" rx="2.5"/>'
                '<path d="M8 7l1 1.5L10 7M12 7l1 1.5L14 7M8 11.5l1 1.5 1-1.5M13 11.5l1 1.5 1-1.5M8 16l1 1.5L10 16'
                'M11.5 16l1 1.5 1-1.5"/>'),
    "Nisaba": ("the ear of barley",
               '<path d="M12 22V6"/><path d="M12 6c-2-1-2-3 0-4 2 1 2 3 0 4M12 10c-3 0-4-2-4-4 2.5 0 4 1.5 4 4'
               'M12 10c3 0 4-2 4-4-2.5 0-4 1.5-4 4M12 14.5c-3 0-4-2-4-4 2.5 0 4 1.5 4 4M12 14.5c3 0 4-2 4-4'
               '-2.5 0-4 1.5-4 4"/>'),
    "Geshtu-E": ("the ear: his name means ear, understanding",
                 '<path d="M7 10a5.5 5.5 0 0 1 11 0c0 3-2 4-3 5.5s-1 4-3.5 4.5c-1.5.3-2.5-.5-3-1.5"/>'
                 '<path d="M10 10a2.5 2.5 0 0 1 5 0c0 1.5-1.5 2-2 3"/>'),
    # ---- Lakota
    "Hnašká": ("the frog",
               '<ellipse cx="12" cy="13" rx="5" ry="4.5"/><circle cx="9" cy="8.5" r="1.8"/><circle cx="15" cy="8.5" r="1.8"/>'
               '<path d="M7.5 15.5 4 19l3 .5M16.5 15.5 20 19l-3 .5M8 11l-3.5-1M16 11l3.5-1"/>'),
    "Hunúŋpa": ("the bear's paw",
                '<path d="M6 14c0-3 3-4.5 6-4.5s6 1.5 6 4.5-2 6-6 6-6-3-6-6z"/>'
                '<circle cx="5.5" cy="9" r="1.6"/><circle cx="9.3" cy="5.8" r="1.6"/><circle cx="14.7" cy="5.8" r="1.6"/>'
                '<circle cx="18.5" cy="9" r="1.6"/>'),
    "Iktómi": ("the spider's web",
               '<path d="M12 2v20M3 7l18 10M3 17 21 7"/>'
               '<path d="M12 5.5 16.6 8.8l0 5.4L12 18.5l-4.6-4.3V8.8z"/><path d="M12 9.2l2.4 1.4v2.8L12 14.8l-2.4-1.4'
               'v-2.8z"/>'),
    "Kssa": ("the morning star",
             '<path d="M12 2l2 6 6-2-4 6 4 6-6-2-2 6-2-6-6 2 4-6-4-6 6 2z"/>'
             '<circle cx="12" cy="12" r="1.2" ' + D + '/>'),
    "Matȟó": ("the fish: the bear taught fishing",
              '<path d="M3 12c4-6 11-6 14 0-3 6-10 6-14 0z"/><path d="M17 12l4-4v8z"/>'
              '<circle cx="7" cy="11" r=".9" ' + D + '/><path d="M11 9.5c1 1.5 1 3.5 0 5"/>'),
    "Ptesáŋwiŋ": ("the white buffalo",
                  '<path d="M7 8C4 8 3 5.5 4 4M17 8c3 0 4-2.5 3-4"/>'
                  '<path d="M7 8c1-1.5 3-2 5-2s4 .5 5 2c1.5 2 1 5-.5 7.5S14 21 12 21s-3-3-4.5-5.5S5.5 10 7 8z"/>'
                  '<circle cx="9.8" cy="11.5" r=".8" ' + D + '/><circle cx="14.2" cy="11.5" r=".8" ' + D + '/>'
                  '<path d="M10.5 17.5h3"/>'),
    "Wiyóhiyaŋpa": ("the east wind",
                    '<path d="M3 8h11a3 3 0 1 0-3-3M3 12h15a3 3 0 1 1-3 3M3 16h7a2 2 0 1 1-2 2"/>'),
    "Wóhpe": ("the falling star",
              '<path d="M16 4l1.2 3.3 3.3 1.2-3.3 1.2L16 13l-1.2-3.3-3.3-1.2 3.3-1.2z"/>'
              '<path d="M11 11 4 18M9 9.5 5 13.5M13 13l-4 4"/>'),
    "Zuzéča": ("the snake",
               '<path d="M18 5c-2-2-5-1-5 1.5S16 10 16 12.5s-3 3.5-5.5 2-5.5 0-5.5 2.5S7 21 9 21h6"/>'
               '<circle cx="17.5" cy="5.5" r=".8" ' + D + '/><path d="M19 4.5l2-1"/>'),
    # ---- Norse
    "Mimir": ("Mimir's well",
        '<path d="M4 8l8-5 8 5M6 7v7M18 7v7M6 10h12M12 10v2.5"/><path d="M10.6 12.5h2.8l-.3 2h-2.2z"/>''<ellipse cx="12" cy="16.5" rx="7" ry="1.8"/><path d="M5 16.5V21h14v-4.5"/>'),
    "Gefjon": ("the plough",
        '<path d="M3 5l6 7h11M5.5 8l-2 1.5"/><path d="M11 12l-2 6h7l-1.5-6"/><circle cx="19" cy="16.5" r="2"/>''<path d="M19 12v2.5"/>'),
    "Odin": ("the raven, Huginn, thought",
        '<path d="M4 17c2-.5 3.5-2 5-4 1.5-2.5 3.5-4 6-4l2-2c1.5-.5 3 .5 3 2l1.5.8-1.8.7c-.2 3-2 5.5-5 6.5l-3 1-5 2.5 1.5-3z"/>''<path d="M12.5 16.5l-.5 3.5M15 16l.5 4M11 20h2M14.5 20h2M8.5 14c2.5 0 4.5-1 6-3"/>''<circle cx="17.8" cy="8.6" r=".6" ' + D + '/>'),
    "Frigg": ("the spindle she spins with",
              '<path d="M12 2v20"/><path d="M12 13c-3.5 0-5 1.5-5 3s1.5 2 5 2 5-.5 5-2-1.5-3-5-3z"/>'
              '<path d="M12 5c2.5 1 2.5 3 0 4-2.5 1-2.5 3 0 4M12 5c-2.5 1-2.5 3 0 4"/>'),
    "Sága": ("the cup she drinks from with Odin",
             '<path d="M6 4h12l-1 6a5 5 0 0 1-10 0z"/><path d="M12 15v4M8 21h8"/><path d="M6.5 7h11"/>'),
    "Snotra": ("a bone comb, for her care",
        '<rect x="3" y="9" width="18" height="6" rx="1.5"/><path d="M3 12h18"/>''<path d="M5 9V5M8 9V5M11 9V5M14 9V5M17 9V5M5 15v4M8 15v4M11 15v4M14 15v4M17 15v4M20 9V6M20 15v3"/>'),
    "Vör": ("the oath ring",
            '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="5"/>'
            '<path d="M10.5 4.2c0-1.4 3-1.4 3 0M12 1.8v1"/>'),
    "Alviss": ("the dwarf's anvil",
               '<path d="M4 7h14c0 2.5-2 4-5 4v3h3v3H7v-3h3v-3C6 11 4 9.5 4 7z"/><path d="M18 7l3 1"/>'
               '<path d="M6 20h12"/>'),
    "Heimdallr": ("Gjallarhorn",
        '<path d="M3 15.5c6 0 11-3 14.5-9l3.5 2C17.5 15 10 19 3 18.5z"/><ellipse cx="19.2" cy="7.4" rx="2" ry="1.1" ''transform="rotate(30 19.2 7.4)"/><path d="M8 15.2l.6 3M12.5 13l1.2 3"/><path d="M3 15.5v3"/>'),
    "Kvasir": ("the cauldron of the mead of poetry",
               '<path d="M4 9h16c0 6-3.5 10-8 10S4 15 4 9z"/><path d="M3 9h18"/>'
               '<path d="M7 19l-1 2M17 19l1 2"/><path d="M9 6c0-2 1.5-2 1.5-4M13.5 6c0-2 1.5-2 1.5-4"/>'),
    "Tyr": ("Tiwaz, his rune",
            '<path d="M12 3v18M12 3 6 9M12 3l6 6"/>'),
    "Utgard-Loki": ("Utgard, the fortress of illusions",
                    '<path d="M4 21V9h3v3h3V6h4v6h3V9h3v12z"/><path d="M10 21v-5a2 2 0 0 1 4 0v5"/>'
                    '<path d="M3 5c2-1.5 4 1.5 6 0M15 4c2-1.5 4 1.5 6 0"/>'),
    "Vafthrudnir": ("the loom: his name means mighty weaver",
                    '<path d="M5 3v18M19 3v18M3 5h18"/><path d="M8 5v11M11 5v11M14 5v11M17 5v11"/>'
                    '<path d="M5 12h14M5 16h14"/><path d="M7 19h10"/>'),
    # ---- Iranian
    "Anahita": ("the waters",
                '<path d="M3 10c2-2 4-2 6 0s4 2 6 0 4-2 6 0M3 15c2-2 4-2 6 0s4 2 6 0 4-2 6 0M3 20c2-2 4-2 6 0'
                's4 2 6 0 4-2 6 0"/><path d="M12 2.5c1.5 2 2.5 3 2.5 4a2.5 2.5 0 0 1-5 0c0-1 1-2 2.5-4z"/>'),
    "Ahura Mazda": ("the winged disc",
        '<circle cx="12" cy="9.5" r="2.2"/>''<path d="M9.8 9.5H2.5c.8 1.6 2.5 2.4 5 2.5M9.8 11.2H4.5c1 1.5 2.5 2 5 2M14.2 9.5h7.3c-.8 1.6-2.5 2.4-5 2.5''M14.2 11.2h5.3c-1 1.5-2.5 2-5 2"/><path d="M10.5 12.5 9.5 18h5l-1-5.5M10 15.5h4M8 20.5h8"/>'),
    "Chista": ("the sacred fire",
               '<path d="M12 13c-3-1.5-3.5-5 0-10 1 2.5 4 4 4 7a4 4 0 0 1-4 3z"/><path d="M12 13c-1-1-1-2.5 0-4'
               ' 1 1.5 1.5 3 0 4"/><path d="M6 14h12l-2 3H8zM10 17v3h4v-3M7 21h10"/>'),
    # ---- Roman
    "Egeria": ("the grotto of her spring",
        '<path d="M4 20v-8a8 8 0 0 1 16 0v8"/><path d="M7.5 16.5c1.5-1 3-1 4.5 0s3 1 4.5 0"/>''<path d="M12 7c1 1.4 1.6 2.3 1.6 3a1.6 1.6 0 0 1-3.2 0c0-.7.6-1.6 1.6-3z"/><path d="M2.5 20h19"/>'),
    "Fabulinus": ("a child's first words",
                  '<path d="M4 5h16v10H10l-4 4v-4H4z"/><path d="M8 9.5h1M11.5 9.5h1M15 9.5h1"/>'),
    "Minerva": ("her crested helmet",
                '<path d="M6 21v-8c0-4.5 2.5-7 6-7s6 2.5 6 7v8"/><path d="M6 15h5v6M18 15h-3v6"/>'
                '<path d="M12 6c0-2.5 3-4 7-4-1 2-2 3.5-4 4.5"/><path d="M9 11h6"/>'),
    "Providentia": ("the globe and sceptre",
                    '<circle cx="9" cy="14" r="6"/><path d="M3 14h12M9 8c-2.5 3-2.5 9 0 12M9 8c2.5 3 2.5 9 0 12"/>'
                    '<path d="M18 3v18"/><circle cx="18" cy="3.5" r="1.2" ' + D + '/>'),
    "Neptune": ("the trident",
                '<path d="M12 21V4M12 4l-1.5 2M12 4l1.5 2"/><path d="M6 4v4a6 6 0 0 0 12 0V4"/>'
                '<path d="M6 4 5 6M6 4l1 2M18 4l-1 2M18 4l1 2"/>'),
    # ---- Slavic
    "Gamayun": ("the prophetic bird",
                '<path d="M14 6c-3 0-5 2-5 5l-5 1.5L9 14c1 2 3 3 5 3l3 5M9 14c-2 3-2 5-1 7"/>'
                '<path d="M14 6c2 0 3 1.5 3 3l2.5 .5L17 11c0 2-1 4-3 6"/><path d="M14 6c0-2 1-3 2.5-3.5M14 6'
                'c-1-1.5-1-3 0-4"/><circle cx="15.3" cy="8.5" r=".7" ' + D + '/>'),
    "Veles": ("the horns of Veles",
              '<path d="M5 3c-1.5 4 0 7 3 8M19 3c1.5 4 0 7-3 8"/><path d="M8 11h8l-4 10z"/><path d="M10 14h4"/>'),
    # ---- Vietnamese
    "Văn Xương": ("the scholar's winged hat",
                  '<path d="M8 16V9c0-3 2-5 4-5s4 2 4 5v7z"/><path d="M6 16h12v3H6z"/>'
                  '<path d="M8 12c-2 0-4-1-5.5-3M16 12c2 0 4-1 5.5-3"/><ellipse cx="3" cy="8.5" rx="1.2" ry=".8"/>'
                  '<ellipse cx="21" cy="8.5" rx="1.2" ry=".8"/>'),
    # ---- Yoruba
    "Ọrunmila": ("the Ifá divination tray",
                 '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/>'
                 '<path d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21"/>'
                 '<path d="M10.5 10.5v3M13.5 10.5v3"/>'),
    "Ọbatala": ("the snail, his sacred animal",
                '<path d="M3 18h15c2 0 3-1.5 3-3V9"/><path d="M19.5 9 18 6.5M21 9l1-2.5"/>'
                '<path d="M15 18a6.5 6.5 0 1 0-12-3.5"/><path d="M12 15.5a3.5 3.5 0 1 0-6.5-1.5 1.5 1.5 0 0 0 3 0"/>'),
    "Ọsanyin": ("the healing leaves",
                '<path d="M12 22V12"/><path d="M12 12C7 12 4 9 4 4c5 0 8 3 8 8M12 12c5 0 8-3 8-8-5 0-8 3-8 8"/>'
                '<path d="M12 16c-3 0-5-1-6-3M12 16c3 0 5-1 6-3"/><path d="M7 7l5 5M17 7l-5 5"/>'),
    "Aaja": ("the whirlwind",
             '<path d="M3 5h18M5 9h14M7 13h9M9 17h5M11 21h2"/><path d="M21 5c-1 2-2 3-2 4M16 13c0 2-1 3-2 4"/>'),
}


def svg(name, colour="#e8e8ec", stroke=1.75):
    body = ICONS.get(name, ("", ""))[1]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" '
            f'stroke="{colour}" stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round" '
            f'color="{colour}">{body}</svg>')
