-- Remove layout markers before Pandoc's plain writer turns them into text.
function HorizontalRule() return {} end
function Image(image) return image.caption end
function Strikeout(span) return span.content end

function BulletList(list)
  local blocks = pandoc.Blocks{}
  for _, item in ipairs(list.content) do
    blocks:extend(item)
  end
  return blocks
end

function Table(tbl)
  local blocks = pandoc.Blocks(tbl.caption.long)
  local function append_rows(rows)
    for _, row in ipairs(rows) do
      local cells = {}
      for _, cell in ipairs(row.cells) do
        local text = pandoc.utils.stringify(cell.contents)
        if text ~= "" then table.insert(cells, text) end
      end
      table.insert(blocks, pandoc.Para{pandoc.Str(table.concat(cells, ", "))})
    end
  end
  append_rows(tbl.head.rows)
  for _, body in ipairs(tbl.bodies) do
    append_rows(body.head)
    append_rows(body.body)
  end
  append_rows(tbl.foot.rows)
  return blocks
end
