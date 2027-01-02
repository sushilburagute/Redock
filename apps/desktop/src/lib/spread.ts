const KEY = 'spread-next'

/** Whether Cover Flow should spread its covers out the next time it opens. */
export const spreadIsDue = () => localStorage.getItem(KEY) === 'yes'

export const spreadNext = () => localStorage.setItem(KEY, 'yes')

export const spreadDone = () => localStorage.removeItem(KEY)
