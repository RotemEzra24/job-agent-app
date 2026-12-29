// One-column, black and white, real text only: easy to read for people and for applicant tracking systems.
#let cv = json("cv.json")
#let he = cv.language == "he"
#let fs = float(sys.inputs.at("size", default: "10"))
#let ink = rgb("#1a1a1a")
#let grey = luma(90)
#set document(title: cv.name + " - CV", author: cv.name)
#set page(paper: "a4", margin: (x: 1.6cm, top: 1.3cm, bottom: 1.2cm))
#set text(font: ("Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"), size: fs * 1pt, fill: ink,
  lang: cv.language, dir: if he { rtl } else { ltr }, hyphenate: false)
#set par(leading: 0.5em, spacing: 0.6em)
#set list(indent: 0.2em, body-indent: 0.5em, spacing: 0.5em, marker: [•])
#let title(t) = {
  v(0.95em)
  text(size: fs * 1.1pt, weight: "bold", tracking: if he { 0em } else { 0.04em }, upper(t))
  v(-0.3em)
  line(length: 100%, stroke: 0.6pt + ink)
  v(0.05em)
}
#let label(en, h) = if he { h } else { en }

#align(center)[
  #text(size: 22pt, weight: "bold", cv.name) \
  #v(0.1em)
  #text(size: 11pt, cv.headline) \
  #v(0.15em)
  #text(size: 9pt, fill: grey, cv.contact.map(c => {
    let t = text(dir: if c.ltr { ltr } else { rtl }, c.label)
    if c.url != "" { link(c.url, t) } else { t }
  }).join([#h(0.45em)|#h(0.45em)]))
]
#if cv.profile.len() > 0 {
  title(label("Profile", "תקציר"))
  par(cv.profile.join(" "))
}
#let skills = if cv.skills.len() > 0 {
  title(label("Skills", "כישורים"))
  for g in cv.skills { block(above: 0.45em, below: 0.45em)[#text(weight: "bold", g.group + ":") #g.items.join(", ")] }
}
#skills
#for s in cv.sections {
  title(s.title)
  for it in s.items {
    block(below: 0.4em, above: 0.85em, breakable: false)[
      #grid(columns: (1fr, auto), column-gutter: 1em, row-gutter: 0.5em, align: (start, end),   // a grid keeps its sides in mixed Hebrew and English
        text(weight: "bold", it.heading), text(size: fs * 0.95pt, dir: ltr, it.dates),
        ..if it.sub != "" { (text(size: fs * 0.95pt, fill: grey, it.sub), []) })
    ]
    if it.bullets.len() > 0 { list(..it.bullets) }
  }
}
#if cv.languages.len() > 0 {
  title(label("Languages", "שפות"))
  cv.languages.join(", ")
}
