import { Fragment } from 'react'
import { Link } from 'react-router'
import { allowedHref, buttonTo, isSitePath } from './pageLinks'

// Draws a page's document (the JSON the admin editor saves; checked by pages/content.py).
// Every piece is a React element, so text is always shown as text: never as HTML.
// Unknown pieces are skipped. `photoUrl(attrs)` gives a photo's address: public pages carry
// `url`, the admin preview looks it up from the page's photos. `preview` makes links inert.
export default function RichText({ doc, photoUrl = (attrs) => attrs.url, preview = false }) {
  const ctx = { photoUrl, preview }
  return <div className="flex flex-col gap-5">{nodes(doc?.content, ctx)}</div>
}

function nodes(list, ctx) {
  return (list || []).map((node, i) => <Block key={i} node={node} ctx={ctx} />)
}

const TEXT = 'text-[17px] leading-relaxed text-body'

function Block({ node, ctx }) {
  switch (node.type) {
    case 'paragraph':
      return node.content?.length ? <p className={TEXT}>{inline(node.content, ctx)}</p> : <div aria-hidden="true" className="h-2" />
    case 'heading':
      return node.attrs?.level === 3 ? (
        <h3 className="mt-2 text-xl sm:text-2xl">{inline(node.content, ctx)}</h3>
      ) : (
        <h2 className="mt-4 text-2xl sm:text-3xl">{inline(node.content, ctx)}</h2>
      )
    case 'bulletList':
      return <ul className={`${TEXT} flex list-disc flex-col gap-2 pl-6 marker:text-primary`}>{nodes(node.content, ctx)}</ul>
    case 'orderedList':
      return (
        <ol start={node.attrs?.start || 1} className={`${TEXT} flex list-decimal flex-col gap-2 pl-6 marker:font-bold marker:text-primary`}>
          {nodes(node.content, ctx)}
        </ol>
      )
    case 'listItem':
      return (
        <li className="pl-1">
          <div className="flex flex-col gap-2">{nodes(node.content, ctx)}</div>
        </li>
      )
    case 'blockquote':
      return <blockquote className="flex flex-col gap-3 border-l-4 border-primary pl-5 italic">{nodes(node.content, ctx)}</blockquote>
    case 'horizontalRule':
      return <hr className="my-2 border-line" />
    case 'photo': {
      const url = ctx.photoUrl(node.attrs || {})
      if (!url) return null
      return (
        <figure>
          <img src={url} alt={node.attrs.alt || ''} loading="lazy" className="w-full rounded-2xl border border-line object-cover" />
          {node.attrs.caption && <figcaption className="mt-2 text-sm text-muted">{node.attrs.caption}</figcaption>}
        </figure>
      )
    }
    case 'button': {
      const { label, link } = node.attrs || {}
      const className = 'inline-flex min-h-[52px] items-center rounded-[10px] bg-primary px-6 text-base font-bold text-white'
      return (
        <div>
          {ctx.preview ? (
            <span className={className}>{label}</span>
          ) : (
            <Link to={buttonTo(link)} className={`${className} hover:bg-primary-hover`}>
              {label}
            </Link>
          )}
        </div>
      )
    }
    default:
      return null
  }
}

function inline(list, ctx) {
  return (list || []).map((node, i) => {
    if (node.type === 'hardBreak') return <br key={i} />
    if (node.type !== 'text' || typeof node.text !== 'string') return null
    // Marks wrap the text one inside the other: bold inside a link, and so on.
    const content = (node.marks || []).reduce((child, mark) => wrap(child, mark, ctx), node.text)
    return <Fragment key={i}>{content}</Fragment>
  })
}

function wrap(child, mark, ctx) {
  switch (mark.type) {
    case 'bold':
      return <strong className="font-bold text-ink">{child}</strong>
    case 'italic':
      return <em>{child}</em>
    case 'underline':
      return <u>{child}</u>
    case 'link': {
      const href = mark.attrs?.href
      if (!allowedHref(href)) return child
      const className = 'font-semibold text-primary underline underline-offset-2 hover:text-primary-hover'
      if (ctx.preview) return <span className={className}>{child}</span>
      if (isSitePath(href)) return <Link to={href} className={className}>{child}</Link>
      const outside = href.toLowerCase().startsWith('https://')
      return (
        <a href={href} className={className} {...(outside ? { target: '_blank', rel: 'noopener noreferrer nofollow' } : {})}>
          {child}
        </a>
      )
    }
    default:
      return child
  }
}
