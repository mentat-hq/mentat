import {EditorView,basicSetup} from "codemirror"
import {drawSelection} from "@codemirror/view"
import {python} from "@codemirror/lang-python"
import {vim} from "@replit/codemirror-vim"
window.mk=(el,doc,v)=>new EditorView({parent:el,doc,extensions:[...(v?[vim()]:[]),basicSetup,drawSelection({cursorBlinkRate:0}),python()]})
