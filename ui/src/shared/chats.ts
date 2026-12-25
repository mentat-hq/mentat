/** What the chat page tells mentat's section in the Explorer. head: the day, on its first row; id "": the open chat. */
export interface ChatRow { id: string; title: string; on: boolean; head: string }
export interface ChatRows { rows: ChatRow[]; waiting: boolean; busy: boolean; ghost: boolean; faded: boolean }
