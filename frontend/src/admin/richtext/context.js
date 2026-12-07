import { createContext } from 'react'

// Things the photo and button pieces inside the editor need from the page around them:
// the page's uploaded photos ({id: url}) and where a button can link to.
export const EditorExtras = createContext({ images: {}, linkOptions: [] })
