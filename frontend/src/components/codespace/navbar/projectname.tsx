import {useContext} from "react";
import {ProjectContext} from "../projectContext";

export default function ProjectName() {
    const {projectName} = useContext(ProjectContext);

    return <div>{projectName}</div>;
}
