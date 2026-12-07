import { Node, ReactNodeViewRenderer } from '@tiptap/react'
import { ButtonView, PhotoView } from './NodeViews'

// A photo uploaded to this page. Only its id, description and caption are saved; the
// address comes from the page's photo list (the server checks the id belongs to the page).
export const Photo = Node.create({
  name: 'photo',
  group: 'block',
  atom: true,
  selectable: true,
  addAttributes() {
    return {
      image: { default: null, rendered: false },
      alt: { default: '', rendered: false },
      caption: { default: '', rendered: false },
    }
  },
  // Used when copying and pasting inside the editor.
  parseHTML() {
    return [
      {
        tag: 'figure[data-vl-photo]',
        getAttrs: (el) => ({ image: Number(el.dataset.image) || null, alt: el.dataset.alt || '', caption: el.dataset.caption || '' }),
      },
    ]
  },
  renderHTML({ node }) {
    const { image, alt, caption } = node.attrs
    return ['figure', { 'data-vl-photo': '', 'data-image': String(image ?? ''), 'data-alt': alt, 'data-caption': caption }]
  },
  addNodeView() {
    return ReactNodeViewRenderer(PhotoView)
  },
})

// A big button that goes to a place on the wholesaler's own site.
export const PageButton = Node.create({
  name: 'button',
  group: 'block',
  atom: true,
  selectable: true,
  addAttributes() {
    return {
      label: { default: 'Apply for a trade account', rendered: false },
      link: { default: 'apply', rendered: false },
    }
  },
  parseHTML() {
    return [{ tag: 'div[data-vl-button]', getAttrs: (el) => ({ label: el.dataset.label || '', link: el.dataset.link || 'apply' }) }]
  },
  renderHTML({ node }) {
    return ['div', { 'data-vl-button': '', 'data-label': node.attrs.label, 'data-link': node.attrs.link }]
  },
  addNodeView() {
    return ReactNodeViewRenderer(ButtonView)
  },
})
