import {languages} from "@codemirror/language-data";
import {LanguageDescription} from "@codemirror/language";
import {Extension} from "@codemirror/state";

/**
 * Detects the language from a file path by extension and lazily loads
 * the corresponding CodeMirror language support extension.
 * Returns null if no matching language is found (editor still works, just no highlighting).
 */
export async function loadLanguageForFile(
    filePath: string
): Promise<Extension | null> {
    const desc = LanguageDescription.matchFilename(languages, filePath);
    if (!desc) return null;
    return desc.load(); // dynamic import, returns LanguageSupport (an Extension)
}
