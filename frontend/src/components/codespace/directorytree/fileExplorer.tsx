"use client";

import {useContext, useEffect, useRef, useState, MouseEventHandler} from "react";

import FileToolBar from "./toolBar";
import NewElement from "./newElement";
import GutterRenderer from "./gutterRenderer";
import DropHighlighter from "./dropHighlighter";
import ProjectStructureContext from "./projectStructureProvider";
import RenderElements from "./renderElements";
import LoadingSpinner from "@/components/loadingspinner";

export default function FileExplorer({showExplorer}: {showExplorer: boolean}) {
    const {loading} = useContext(ProjectStructureContext);
    const [cursorY, setCursorY] = useState(0);
    const [isDragging, setIsDragging] = useState<boolean>(false);
    const [width, setWidth] = useState(256);
    const fileStructureRef = useRef(null);

    const minWidth = 128;
    const maxWidth = 320;

    const handleMouseMove: MouseEventHandler = (event) => {
        const containerRect = fileStructureRef.current.getBoundingClientRect();
        const offsetY =
            event.clientY -
            containerRect.top +
            fileStructureRef.current.scrollTop;
        setCursorY(offsetY);
    };

    const handleMouseUp = (event) => {
        event.preventDefault();
        setIsDragging(false);
    };

    const handleMouseDown = (event) => {
        event.preventDefault();
        setIsDragging(true);
    };

    useEffect(() => {
        const handleMouseMove = (event) => {
            event.preventDefault();
            if (!isDragging) return;
            setWidth(Math.max(minWidth, Math.min(maxWidth, event.clientX)));
        };

        document.addEventListener("mousemove", handleMouseMove);
        document.addEventListener("mouseup", handleMouseUp);

        return () => {
            document.removeEventListener("mousemove", handleMouseMove);
            document.removeEventListener("mouseup", handleMouseUp);
        };
    }, [isDragging]);

    if (loading) {
        return (
            <div
                className="h-full max-w-lg flex-none bg-muted grid place-content-center"
                style={{width}}
            >
                <LoadingSpinner width={width / 2} height={width / 2} />
            </div>
        );
    }

    return (
        <div
            hidden={!showExplorer}
            className="relative h-full max-w-lg flex-none bg-muted"
            style={{width}}
        >
            <div className="h-full p-2 flex flex-col font-sans">
                <FileToolBar />
                <ul
                    id="file-explorer"
                    ref={fileStructureRef}
                    className="relative py-1 flex flex-col overflow-y-scroll"
                    onMouseMove={handleMouseMove}
                    onDragOver={handleMouseMove}
                >
                    <RenderElements parent="" level={0} />
                    <NewElement folderPath="" />
                    <GutterRenderer />
                    <DropHighlighter y={cursorY} />
                </ul>
            </div>
            <div
                className="absolute top-0 right-0 h-full w-2 grid place-content-center cursor-ew-resize"
                onMouseDown={handleMouseDown}
                onMouseUp={handleMouseUp}
            >
                <div className="h-6 w-0.5 bg-muted-foreground rounded-full"></div>
            </div>
        </div>
    );
}
