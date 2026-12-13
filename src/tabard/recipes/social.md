# Social posts

`social-square` (1080 by 1080 px), `social-portrait` (1080 by 1350) and `social-story` (1080 by 1920) are built in: the
logo, a headline set large and a picture, on the kit's `primary`. The document's format is the layout's name, and a PNG
has exactly those pixels.

```python
import tabard as tb

post = tb.Document("Open mat", format="social-square")
post.page(layout="social-square", headline="Open mat every Friday evening")
# picture=tb.image("photo.jpg", alt="...") fills the strip across the foot, cropped to it
print(post.save("post.png") or "no problems")  # post-1.png, 1080 by 1080 px

story = tb.Document("Open mat story", format="social-story")
story.page(layout="social-story", headline="Open mat every Friday evening")
print(story.save("story.png") or "no problems")
```

- The logo is drawn in the variant the colour needs; the headline is checked on it.
- A story keeps its top and foot clear of the app's own buttons.
- `footer="fernhill.example"` is an optional line under the picture; the picture is a little shorter to make room.
- To change a layout, copy it: `tabard brand init kit --from tabard` writes the page layouts into the kit to edit.
