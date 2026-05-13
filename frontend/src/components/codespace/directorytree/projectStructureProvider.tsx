import {
    ReactNode,
    createContext,
    useCallback,
    useContext,
    useEffect,
    useReducer,
    useState,
} from "react";
import {
    ElementCreationState,
    ProjectStructureAction,
    ProjectStructureContextType,
} from "./types";
import {projectStructureReducer} from "./projectStructureReducer";
import {ProjectContext} from "../projectContext";
import {parseProjectStructure} from "./utils";

export const ProjectStructureContext =
    createContext<ProjectStructureContextType>({
        projectStructure: [],
        projectStructureDispatch: () => {},
        elementCreationState: {
            currentFile: "",
            showInput: false,
            itemType: "file",
        },
        setElementCreationState: () => {},
        isGlobalDragging: false,
        setIsGlobalDragging: () => {},
        loading: true,
    });

export const ProjectStructureProvider = ({children}: {children: ReactNode}) => {
    const {socket} = useContext(ProjectContext);
    const [loading, setLoading] = useState(true);

    const [projectStructure, dispatch] = useReducer(
        projectStructureReducer,
        []
    );

    useEffect(() => {
        if (!socket) return;
        socket.emit("getProjectStructure", (val: {success: boolean; data: string[]}) => {
            if (val?.success) {
                dispatch({
                    type: "rollback",
                    prevState: parseProjectStructure(val.data),
                    itemPath: "",
                });
            }
            setLoading(false);
        });

        const handleFileTreeUpdate = (structure: string[]) => {
            dispatch({
                type: "rollback",
                prevState: parseProjectStructure(structure),
                itemPath: "",
            });
        };
        socket.on("fileTreeUpdate", handleFileTreeUpdate);
        return () => {
            socket.off("fileTreeUpdate", handleFileTreeUpdate);
        };
    }, [socket]);

    const projectStructureDispatch = useCallback(
        async (action: ProjectStructureAction) => {
            const prevState = projectStructure;
            dispatch(action);
            try {
                const response = await socket!.emitWithAck(action.type, action);
                if (!response.success) {
                    dispatch({type: "rollback", prevState, itemPath: ""});
                }
            } catch {
                dispatch({type: "rollback", prevState, itemPath: ""});
            }
        },
        [projectStructure, socket]
    );

    const [elementCreationState, setElementCreationState] =
        useState<ElementCreationState>({
            currentFile: "",
            showInput: false,
            itemType: "file",
        });
    const [isGlobalDragging, setIsGlobalDragging] = useState<boolean>(false);

    return (
        <ProjectStructureContext.Provider
            value={{
                projectStructure,
                projectStructureDispatch,
                elementCreationState,
                setElementCreationState,
                isGlobalDragging,
                setIsGlobalDragging,
                loading,
            }}
        >
            {children}
        </ProjectStructureContext.Provider>
    );
};

export default ProjectStructureContext;
