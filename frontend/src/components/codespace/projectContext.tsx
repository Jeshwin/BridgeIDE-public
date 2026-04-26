import {createContext, useContext} from "react";
import {Socket} from "socket.io-client";

export const ProjectContext = createContext<{
    projectName: string;
    socket?: Socket;
    isInstructor: boolean;
    hasTestScript: boolean;
    lockedPaths: Set<string>;
}>({
    projectName: "TheRoost",
    isInstructor: false,
    hasTestScript: false,
    lockedPaths: new Set(),
});

export function ProjectProvider({
    projectName,
    socket,
    isInstructor,
    hasTestScript,
    lockedPaths,
    children,
}: {
    projectName: string;
    socket: Socket;
    isInstructor: boolean;
    hasTestScript: boolean;
    lockedPaths: Set<string>;
    children: React.ReactNode;
}) {
    return (
        <ProjectContext.Provider value={{projectName, socket, isInstructor, hasTestScript, lockedPaths}}>
            {children}
        </ProjectContext.Provider>
    );
}
